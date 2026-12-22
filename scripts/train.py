"""Train and save the classifier.

Usage: python scripts/train.py --features data/features.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import GradientBoostingClassifier  # noqa: E402
from sklearn.metrics import classification_report, roc_auc_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

from stubguard import feedback  # noqa: E402
from stubguard.features import feature_names  # noqa: E402

FEEDBACK_WEIGHT = 3.0      # real decisions outweigh synthetic samples


def make_model() -> GradientBoostingClassifier:
    # shallow trees to limit overfitting
    return GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05,
                                      subsample=0.8, random_state=0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="data/features.csv")
    ap.add_argument("--out", default="models/stubguard_model.joblib")
    ap.add_argument("--feedback", default=str(feedback.DEFAULT), help="reviewer decisions CSV")
    a = ap.parse_args(argv)

    df = pd.read_csv(a.features)
    names = feature_names()
    X, y = df[names].values, df["label"].values
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, stratify=df["kind"], random_state=0)
    m = make_model().fit(Xtr, ytr)
    p = m.predict_proba(Xte)[:, 1]
    print(f"Held-out ROC AUC: {roc_auc_score(yte, p):.4f}")
    print(classification_report(yte, p >= 0.5, target_names=["genuine", "forged"], digits=3))

    fb = feedback.load(a.feedback)
    weights = None
    if len(fb):
        import numpy as np
        X = np.vstack([X, fb[names].values])
        y = np.concatenate([y, fb["label"].astype(int).values])
        weights = np.concatenate([np.ones(len(df)), np.full(len(fb), FEEDBACK_WEIGHT)])
        print(f"Added {len(fb)} reviewer decisions ({int(fb['label'].sum())} altered, "
              f"{int((fb['label'] == 0).sum())} genuine)")
    final = make_model().fit(X, y, sample_weight=weights)   # refit on all data
    imp = dict(zip(names, map(float, final.feature_importances_)))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": final, "features": names, "importances": imp,
                 "trained_on": len(df)}, a.out)
    print("Top features:")
    for n, v in sorted(imp.items(), key=lambda t: -t[1])[:10]:
        print(f"  {v:.3f}  {n}")
    print(f"Saved model to {a.out}")


if __name__ == "__main__":
    main()
