"""Generate the labeled synthetic dataset.

Usage: python -m synth.generate --out data/synth --genuine 600 --per-forgery 120
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
from datetime import date
from pathlib import Path

from stubguard.verify import Registry

from .forge import FORGERIES, make_genuine


def covered(ein: str, coverage: float) -> bool:
    """Stable per-employer coin flip: real payroll data sources cover only some employers."""
    return int(hashlib.sha1(ein.encode()).hexdigest(), 16) % 1000 < coverage * 1000


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synth")
    ap.add_argument("--genuine", type=int, default=600)
    ap.add_argument("--per-forgery", type=int, default=150)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--coverage", type=float, default=0.75, help="share of employers in the payroll registry")
    ap.add_argument("--max-date", default=date.today().isoformat(), help="latest pay date to generate (YYYY-MM-DD)")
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

    rows, truths = [], []
    for i, (kind, fn) in enumerate(jobs):
        year = rng.choice(years)
        if kind == "genuine":
            pdf, meta = make_genuine(rng, year, max_date)
        else:
            pdf, meta = fn(rng, year, max_date)
        name = f"stub_{i:05d}.pdf"
        (out / name).write_bytes(pdf)
        t = meta.get("truth")
        if t and covered(t["ein"], a.coverage):
            truths.append(t)
        rows.append(
            {
                "file": name,
                "label": meta["label"],
                "kind": meta["kind"],
                "variant": meta.get("variant", ""),
                "template": meta["template"],
                "tells": meta.get("tells", ""),
                "direction": meta.get("direction", ""),
            }
        )
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(jobs)}")

    with open(out / "labels.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    Registry.from_truths(truths).save(out / "registry.json")
    print(f"Wrote {len(rows)} documents to {out} ({len(truths)} paychecks in registry.json)")


if __name__ == "__main__":
    main()