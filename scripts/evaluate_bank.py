"""Evaluate bank statement checks on freshly generated statements.

Usage: python scripts/evaluate_bank.py --n 40
"""

from __future__ import annotations

import argparse
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stubguard.analyze import analyze_file
from synth import bank


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--report", default="reports/bank_evaluation.md")
    a = ap.parse_args(argv)
    rng = random.Random(11)
    res = defaultdict(lambda: [0, 0])
    with tempfile.TemporaryDirectory() as tmp:
        for fn in (bank.make_genuine, bank.forge_deposit_overlay, bank.forge_clean_edit):
            for _i in range(a.n):
                pdf, meta = fn(rng, 2026, rng.randint(1, 11))
                p = Path(tmp) / "s.pdf"
                p.write_bytes(pdf)
                key = (meta["kind"], meta["variant"])
                res[key][0] += 1
                res[key][1] += analyze_file(p).risk_score >= 30
    out = [
        "# Bank statement evaluation",
        "",
        f"{a.n} statements per generator. Flagged = risk score >= 30.",
        "",
        "| Kind | Variant | n | Flagged |",
        "|---|---|---|---|",
    ]
    out += [f"| {k} | {v} | {n} | {f / n:.0%} |" for (k, v), (n, f) in sorted(res.items())]
    out += [
        "",
        "Statements that were edited, re-balanced and printed to PDF are internally consistent, so",
        "no single-document check can catch them. The cross-document check (paychecks on pay stubs",
        "must appear as deposits) is what catches those when the applicant's pay stubs are provided.",
    ]
    Path(a.report).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()