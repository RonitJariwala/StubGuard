"""Generate a labelled synthetic dataset.

    python -m synth.generate --out data/synth --genuine 600 --per-forgery 150 --seed 7

Writes PDFs plus labels.csv (file, label, kind, variant, template, tells).
"""
from __future__ import annotations

import argparse
import csv
import random
from datetime import date
from pathlib import Path

from .forge import FORGERIES, make_genuine

    
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synth")
    ap.add_argument("--genuine", type=int, default=600)
    ap.add_argument("--per-forgery", type=int, default=150)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-date", default=date.today().isoformat(),
                    help="latest pay date to generate (YYYY-MM-DD)")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    max_date = date.fromisoformat(a.max_date)
    years = sorted({max_date.year - 1, max_date.year})

    jobs = [("genuine", None)] * a.genuine
    for kind in FORGERIES:
        jobs += [(kind, FORGERIES[kind])] * a.per_forgery
    rng.shuffle(jobs)

    rows = []
    for i, (kind, fn) in enumerate(jobs):
        year = rng.choice(years)
        if kind == "genuine":
            pdf, meta = make_genuine(rng, year, max_date)
        else:
            pdf, meta = fn(rng, year, max_date)
        name = f"stub_{i:05d}.pdf"
        (out / name).write_bytes(pdf)
        rows.append({"file": name, "label": meta["label"], "kind": meta["kind"],
                     "variant": meta.get("variant", ""), "template": meta["template"],
                     "tells": meta.get("tells", "")})
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(jobs)}")

    with open(out / "labels.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} documents to {out}")


if __name__ == "__main__":
    main()
