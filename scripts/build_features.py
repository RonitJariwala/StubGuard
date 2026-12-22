"""Extract features for every document in a dataset.

Usage: python scripts/build_features.py --data data/synth --out data/features.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stubguard.analyze import heuristic_score  # noqa: E402
from stubguard.extract import extract  # noqa: E402
from stubguard.features import build_features, feature_names  # noqa: E402
from stubguard.forensics import run_forensics  # noqa: E402
from stubguard.rules import run_rules  # noqa: E402
from stubguard.verify import Registry, verify  # noqa: E402


def featurize(path: Path, registry=None) -> tuple[dict, float, str]:
    stub, words = extract(path)
    findings = run_rules(stub)
    f2, metrics = run_forensics(path, words, stub.extraction_method)
    findings += f2
    return build_features(stub, findings, metrics), heuristic_score(findings), verify(stub, registry).status


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synth")
    ap.add_argument("--out", default="data/features.csv")
    a = ap.parse_args(argv)
    data = Path(a.data)
    labels = list(csv.DictReader(open(data / "labels.csv")))
    registry = Registry.load(data / "registry.json") if (data / "registry.json").exists() else None
    names = feature_names()
    t0 = time.time()
    rows = []
    for i, row in enumerate(labels):
        try:
            feats, heur, ver = featurize(data / row["file"], registry)
        except Exception as exc:
            print(f"  ! {row['file']}: {exc}")
            continue
        rows.append({**row, "heuristic": round(heur, 5), "verify": ver, **{n: feats.get(n, -1.0) for n in names}})
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(labels)}  ({time.time() - t0:.0f}s)")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} feature rows to {a.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
