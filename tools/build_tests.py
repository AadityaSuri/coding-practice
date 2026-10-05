#!/usr/bin/env python3
"""Build tests/visible.json and tests/hidden.json for one problem.

Usage: python tools/build_tests.py problems/<id>

Inputs come from problems/<id>/_ref/gen_tests.py, expected outputs from
problems/<id>/_ref/reference.py. Hidden tests = edge cases + small + medium + large
random cases (each tagged with a "kind"). Seeded from the problem id, so reruns
produce identical files.
"""
import copy
import importlib.util
import json
import random
import sys
import zlib
from pathlib import Path

N_SMALL, N_MEDIUM, N_LARGE, MAX_EDGE = 18, 14, 6, 15


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    pdir = Path(sys.argv[1]).resolve()
    meta = json.loads((pdir / "meta.json").read_text())
    ref = load(pdir / "_ref" / "reference.py")
    gen = load(pdir / "_ref" / "gen_tests.py")
    solve = getattr(ref, meta["function"])
    rng = random.Random(zlib.crc32(meta["id"].encode()))

    def case(args, kind):
        assert gen.valid(list(args)), f"gen_tests produced an input violating the constraints ({kind}): {json.dumps(args)[:200]}"
        return {"input": copy.deepcopy(list(args)), "expected": solve(*copy.deepcopy(list(args))), "kind": kind}

    visible = [case(a, "visible") for a in gen.visible()]

    seen = {json.dumps(c["input"]) for c in visible}
    hidden = []

    def add(args, kind):
        key = json.dumps(args)
        if kind != "large" and key in seen:
            return
        seen.add(key)
        hidden.append(case(args, kind))

    for a in list(gen.edge())[:MAX_EDGE]:
        add(a, "edge")
    for _ in range(N_SMALL):
        add(gen.small(rng), "small")
    for _ in range(N_MEDIUM):
        add(gen.medium(rng), "medium")
    for _ in range(N_LARGE):
        add(gen.large(rng), "large")

    tests = pdir / "tests"
    tests.mkdir(exist_ok=True)
    (tests / "visible.json").write_text(json.dumps(visible, separators=(",", ":")))
    (tests / "hidden.json").write_text(json.dumps(hidden, separators=(",", ":")))

    meta["tests"] = {"visible": len(visible), "hidden": len(hidden)}
    (pdir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    size = (tests / "hidden.json").stat().st_size
    kinds = {}
    for c in hidden:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"visible={len(visible)} hidden={len(hidden)} {kinds} hidden.json={size / 1e6:.2f}MB")


if __name__ == "__main__":
    main()
