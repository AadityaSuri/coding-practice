"""tmux-style pane layout for the TUI: a tree of splits whose leaves are tab panes.

    leaf:  {"id": 3, "tabs": ["levels", "tests", ...]}
    split: {"dir": "row" | "col", "sizes": [55, 45], "children": [node, node, ...]}

"row" places children side by side (made with |), "col" stacks them (made with _). Sizes are relative
weights (rendered as fr units). A path is the tuple of child indices from the root to a node.
Every function here is pure: it takes a tree and returns a new one.
"""
import copy

MIN_SIZE = 8


def is_leaf(node):
    return "tabs" in node


def leaves(node, path=()):
    """[(path, leaf)] in reading order (left to right, top to bottom)."""
    if is_leaf(node):
        return [(path, node)]
    out = []
    for i, child in enumerate(node["children"]):
        out += leaves(child, path + (i,))
    return out


def get(node, path):
    for i in path:
        node = node["children"][i]
    return node


def find_leaf(tree, leaf_id):
    for path, leaf in leaves(tree):
        if leaf["id"] == leaf_id:
            return path
    return None


def find_tab(tree, tab):
    for path, leaf in leaves(tree):
        if tab in leaf["tabs"]:
            return path
    return None


def max_id(tree):
    return max(leaf["id"] for _, leaf in leaves(tree))


def single(tabs):
    return {"id": 0, "tabs": list(tabs)}


def place(tabs, tab, natural):
    """Insert `tab` into `tabs` at its natural position (by its index in `natural`)."""
    rank = natural.index(tab) if tab in natural else len(natural)
    pos = next((k for k, y in enumerate(tabs) if (natural.index(y) if y in natural else len(natural)) > rank),
               len(tabs))
    tabs.insert(pos, tab)


def _prune(node):
    """Drop empty leaves and collapse splits left with one child. Returns the node or None."""
    if is_leaf(node):
        return node if node["tabs"] else None
    kids, sizes = [], []
    for child, size in zip(node["children"], node["sizes"]):
        child = _prune(child)
        if child is not None:
            kids.append(child)
            sizes.append(size)
    if not kids:
        return None
    if len(kids) == 1:
        return kids[0]
    total = sum(sizes) or 1
    node["children"], node["sizes"] = kids, [round(100 * s / total, 2) for s in sizes]
    return node


def normalize(tree, available):
    """Fit a saved tree to the tabs that exist now: drop unknown tabs and empty panes; tabs the tree
    doesn't mention go into the pane holding the problem statement (else the first pane)."""
    tree = copy.deepcopy(tree) if tree else None
    seen = set()
    if tree:
        for _, leaf in leaves(tree):
            leaf["tabs"] = [t for t in leaf["tabs"] if t in available and t not in seen]
            seen.update(leaf["tabs"])
        tree = _prune(tree)
    missing = [t for t in available if t not in seen]
    if tree is None:
        return single(available)
    if missing:
        path = find_tab(tree, "levels") or leaves(tree)[0][0]
        home = get(tree, path)
        for t in missing:
            place(home["tabs"], t, available)
    return tree


def split(tree, leaf_id, direction, tab):
    """Move `tab` out of leaf `leaf_id` into a new pane beside it (row) or below it (col).
    Returns (tree, new leaf id), or (tree, None) if the pane has only that tab."""
    tree = copy.deepcopy(tree)
    path = find_leaf(tree, leaf_id)
    leaf = get(tree, path)
    if tab not in leaf["tabs"] or len(leaf["tabs"]) < 2:
        return tree, None
    leaf["tabs"].remove(tab)
    new = {"id": max_id(tree) + 1, "tabs": [tab]}
    if path:
        parent = get(tree, path[:-1])
        i = path[-1]
        if parent["dir"] == direction:           # same direction: become a sibling, halving this pane
            half = parent["sizes"][i] / 2
            parent["sizes"][i] = half
            parent["children"].insert(i + 1, new)
            parent["sizes"].insert(i + 1, half)
            return tree, new["id"]
        parent["children"][i] = {"dir": direction, "sizes": [50, 50], "children": [leaf, new]}
        return tree, new["id"]
    return {"dir": direction, "sizes": [50, 50], "children": [leaf, new]}, new["id"]


def move_tab(tree, tab, to_leaf_id, natural):
    """Move `tab` into another pane; a pane left empty closes."""
    tree = copy.deepcopy(tree)
    src = get(tree, find_tab(tree, tab))
    if src["id"] == to_leaf_id:
        return tree
    src["tabs"].remove(tab)
    place(get(tree, find_leaf(tree, to_leaf_id))["tabs"], tab, natural)
    return _prune(tree)


def close_pane(tree, leaf_id, natural):
    """Send every tab of a pane to the next pane in reading order, closing it."""
    order = [leaf["id"] for _, leaf in leaves(tree)]
    if len(order) < 2:
        return tree
    target = order[(order.index(leaf_id) + 1) % len(order)]
    for t in list(get(tree, find_leaf(tree, leaf_id))["tabs"]):
        tree = move_tab(tree, t, target, natural)
    return tree


def join(tree, natural):
    """Everything back into one pane: the first pane's order, other tabs back in their usual places."""
    all_leaves = leaves(tree)
    tabs = list(all_leaves[0][1]["tabs"])
    for _, leaf in all_leaves[1:]:
        for t in leaf["tabs"]:
            place(tabs, t, natural)
    return single(tabs)


def resize(tree, leaf_id, delta):
    """Grow (delta > 0) or shrink the pane within its parent split, trading size with a neighbour."""
    tree = copy.deepcopy(tree)
    path = find_leaf(tree, leaf_id)
    if not path:
        return tree
    parent, i = get(tree, path[:-1]), path[-1]
    j = i + 1 if i + 1 < len(parent["sizes"]) else i - 1
    total = sum(parent["sizes"])
    step = delta * total / 100
    a, b = parent["sizes"][i], parent["sizes"][j]
    step = max(-(a - MIN_SIZE * total / 100), min(step, b - MIN_SIZE * total / 100))
    parent["sizes"][i], parent["sizes"][j] = a + step, b - step
    return tree


def set_boundary(tree, split_path, i, frac):
    """Drag the divider before child i of the split at split_path to `frac` (0..1) of the split's extent."""
    tree = copy.deepcopy(tree)
    node = get(tree, split_path)
    sizes = node["sizes"]
    total = sum(sizes)
    before = sum(sizes[:i - 1])
    pair = sizes[i - 1] + sizes[i]
    lo = MIN_SIZE * total / 100
    first = max(lo, min(frac * total - before, pair - lo))
    sizes[i - 1], sizes[i] = first, pair - first
    return tree


def reorder(tree, tab, step):
    tree = copy.deepcopy(tree)
    tabs = get(tree, find_tab(tree, tab))["tabs"]
    i = tabs.index(tab)
    j = max(0, min(len(tabs) - 1, i + step))
    tabs.insert(j, tabs.pop(i))
    return tree


def neighbour(tree, leaf_id, step):
    """The leaf id `step` places away in reading order (cyclic)."""
    order = [leaf["id"] for _, leaf in leaves(tree)]
    return order[(order.index(leaf_id) + step) % len(order)]
