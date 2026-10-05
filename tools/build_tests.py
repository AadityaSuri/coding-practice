#!/usr/bin/env python3
"""Build tests/level<N>.json for every level of one problem.

Usage: python tools/build_tests.py problems/<id>

Inputs come from _ref/gen_tests.py, expected outputs from _ref/reference.py (run
through the same harness as your solution). Each level file is
{"visible": [...], "hidden": [...]}, every case {"input", "expected", "kind"}.
Seeded from the problem id, so reruns produce identical files.
"""
import copy
import json
import random
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import runner  # noqa: E402

COUNTS = {"edge": 6, "small": 7, "medium": 4, "large": 2}


def main():
    pdir = Path(sys.argv[1]).resolve()
    meta = json.loads((pdir / "meta.json").read_text())
    ref = runner._load_module(pdir / "_ref" / "reference.py", "reference")
    gen = runner._load_module(pdir / "_ref" / "gen_tests.py", "gen_tests")
    counts = {**COUNTS, **meta.get("counts", {})}
    (pdir / "tests").mkdir(exist_ok=True)
    summary = []

    for level in range(1, meta["levels"] + 1):
        rng = random.Random(zlib.crc32(f"{meta['id']}/{level}".encode()))

        def case(inp, kind, level=level):
            assert gen.valid(copy.deepcopy(inp), level), \
                f"level {level} {kind}: generated input violates valid(): {json.dumps(inp)[:200]}"
            expected = runner._execute(meta, ref, copy.deepcopy(inp), pdir)
            return {"input": inp, "expected": json.loads(json.dumps(expected)), "kind": kind}

        visible = [case(i, "visible") for i in gen.visible(level)]
        seen = {json.dumps(c["input"], sort_keys=True) for c in visible}
        hidden = []

        def add(inp, kind):
            key = json.dumps(inp, sort_keys=True)
            if key in seen:
                return
            seen.add(key)
            hidden.append(case(inp, kind))

        for inp in list(gen.edge(level))[:counts["edge"]]:
            add(inp, "edge")
        for kind in ("small", "medium", "large"):
            for _ in range(counts[kind]):
                add(getattr(gen, kind)(rng, level), kind)

        path = pdir / "tests" / f"level{level}.json"
        path.write_text(json.dumps({"visible": visible, "hidden": hidden}, separators=(",", ":")))
        summary.append(f"level {level}: visible={len(visible)} hidden={len(hidden)} "
                       f"({path.stat().st_size / 1e6:.2f}MB)")

    print("\n".join(summary))


if __name__ == "__main__":
    main()
