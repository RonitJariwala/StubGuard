"""How well StubGuard reads and judges pay stub layouts it was never trained on.

Layouts A-C are the training layouts; D and E are held out (see synth/layouts.py).

Usage: python scripts/evaluate_layouts.py --label after
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stubguard.analyze import analyze_file
from stubguard.crosscheck import same_person
from synth import forge
from synth.forge import FORGERIES, PAYROLL_PRODUCER, _sim_in_range, set_meta
from synth.payroll import random_profile
from synth.render import render

MAX = date(2026, 12, 16)
LAYOUTS = "ABCDE"
REPORT = Path(__file__).resolve().parent.parent / "reports"


def close(a, b):
    return a is not None and b is not None and abs(a - b) < 0.015


def field_hits(d, s) -> dict[str, bool]:
    ded = {x.key: x.current for x in d.deductions}
    got = {k: v.current for k, v in s.deductions.items()}
    return {
        "gross pay": close(s.gross and s.gross.current, d.gross.current),
        "net pay": close(s.net and s.net.current, d.net.current),
        "total deductions": close(s.total_deductions and s.total_deductions.current, d.total_ded.current),
        "YTD gross and net": close(s.gross and s.gross.ytd, d.gross.ytd) and close(s.net and s.net.ytd, d.net.ytd),
        "each tax line": all(close(got.get(k), v) for k, v in ded.items() if k in ("fit", "ss", "medicare", "sit")),
        "pay date and period": (s.pay_date, s.period_start, s.period_end) == (d.pay_date, d.period_start, d.period_end),
        "pay frequency": s.pay_frequency == d.profile.frequency,
        "work state": s.work_state == d.profile.state,
        "employer EIN": s.ein == d.profile.ein,
        "employee ID and name": s.employee_id == d.profile.employee_id and same_person(s.employee, d.profile.employee),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="after")
    ap.add_argument("--n", type=int, default=30, help="genuine stubs per layout")
    ap.add_argument("--forged", type=int, default=10, help="forgeries per type, held-out layouts only")
    a = ap.parse_args(argv)
    out: dict = {}
    with tempfile.TemporaryDirectory() as tmp:
        for tpl in LAYOUTS:
            rng = random.Random(f"layout-{tpl}")
            hits: dict[str, int] = {}
            flagged = 0
            for i in range(a.n):
                d = _sim_in_range(random_profile(rng), 2026, rng, MAX)
                pdf, _ = render(d, tpl)
                made = datetime.combine(d.pay_date, datetime.min.time())
                p = Path(tmp) / f"{tpl}{i}.pdf"
                p.write_bytes(set_meta(pdf, PAYROLL_PRODUCER[tpl], PAYROLL_PRODUCER[tpl], made))
                r = analyze_file(p)
                flagged += r.risk_score >= 30
                for k, v in field_hits(d, r.stub).items():
                    hits[k] = hits.get(k, 0) + v
            row = {"fields": {k: v / a.n for k, v in hits.items()}, "false_positives": flagged / a.n}
            if tpl in "DE":
                forge.TEMPLATES = tpl
                caught = total = 0
                for kind, fn in FORGERIES.items():
                    frng = random.Random(f"forged-{tpl}-{kind}")
                    for i in range(a.forged):
                        pdf, _ = fn(frng, 2026, MAX)
                        p = Path(tmp) / f"f{tpl}{kind}{i}.pdf"
                        p.write_bytes(pdf)
                        caught += analyze_file(p).risk_score >= 30
                        total += 1
                forge.TEMPLATES = "ABC"
                row["detected"] = caught / total
            out[tpl] = row
            print(tpl, json.dumps(row))
    REPORT.mkdir(exist_ok=True)
    (REPORT / f"layouts_{a.label}.json").write_text(json.dumps(out, indent=1))
    write_report()


def write_report():
    runs = {
        lab: json.loads((REPORT / f"layouts_{lab}.json").read_text())
        for lab in ("before", "after")
        if (REPORT / f"layouts_{lab}.json").exists()
    }
    if not runs:
        return
    pct = lambda v: f"{v:.0%}"
    lines = [
        "# Reading unfamiliar pay stub layouts",
        "",
        "Layouts A-C are used for training. D and E were designed to mimic real-world variety and are",
        "never trained on: side-by-side tables, labels above values, dollar signs, trailing-minus",
        "deductions, month-name dates, two-digit years, 'Last, First' names, hours before rate.",
        "",
        "Each cell is the share of genuine stubs where the field was read exactly right.",
        "",
    ]
    labels = list(runs)
    cols = [f"{t} ({lab})" for t in LAYOUTS for lab in labels if t in "DE"] + [f"{t}" for t in "ABC"]
    lines += ["| Field | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    fields = list(next(iter(runs.values()))["A"]["fields"])
    last = runs[labels[-1]]
    for f in fields:
        vals = [pct(runs[lab][t]["fields"][f]) for t in "DE" for lab in labels] + [
            pct(last[t]["fields"][f]) for t in "ABC"
        ]
        lines.append(f"| {f} | " + " | ".join(vals) + " |")
    lines += [
        "",
        "| Detection | " + " | ".join(f"{t} ({lab})" for t in "DE" for lab in labels) + " |",
        "|---" * (2 * len(labels) + 1) + "|",
        "| Genuine stubs wrongly flagged | "
        + " | ".join(pct(runs[lab][t]["false_positives"]) for t in "DE" for lab in labels)
        + " |",
        "| Forgeries flagged (all five types) | "
        + " | ".join(pct(runs[lab][t]["detected"]) for t in "DE" for lab in labels)
        + " |",
    ]
    (REPORT / "layouts.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()