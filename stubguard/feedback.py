"""Reviewer decisions saved for retraining. Stores check results only, never the document."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import pandas as pd

from .features import feature_names

DEFAULT = Path(__file__).resolve().parent.parent / "feedback" / "decisions.csv"
FIELDS = ["timestamp", "file_hash", "label", "risk_score"]


def save(features: dict, label: int, file_hash: str, risk_score: int, path: str | Path = DEFAULT) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    names = feature_names()
    new = not path.exists()
    with open(path, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(FIELDS + names)
        w.writerow(
            [datetime.now().isoformat(timespec="seconds"), file_hash, int(label), risk_score]
            + [features.get(n, -1.0) for n in names]
        )


def load(path: str | Path = DEFAULT) -> pd.DataFrame:
    """Latest decision per document."""
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=FIELDS + feature_names())
    df = pd.read_csv(path)
    return df.sort_values("timestamp").drop_duplicates("file_hash", keep="last").reset_index(drop=True)