"""Train the tampering classifier on cached features and save it.

    python scripts/train.py --features data/features.csv --out models/stubguard_model.joblib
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

from stubguard.features import feature_names  # noqa: E402


def make_model() -> GradientBoostingClassifier:
    # Shallow trees + subsampling: we want robust rules of thumb, not memorisation
    return GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05,
                                      subsample=0.8, random_state=0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="data/features.csv")
    ap.add_argument("--out", default="models/stubguard_model.joblib")
    a = ap.parse_args(argv)

    df = pd.read_csv(a.features)
    names = feature_names()
    X, y = df[names].values, df["label"].values
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, stratify=df["kind"], random_state=0)
    m = make_model().fit(Xtr, ytr)
    p = m.predict_proba(Xte)[:, 1]
    print(f"Held-out ROC AUC: {roc_auc_score(yte, p):.4f}")
    print(classification_report(yte, p >= 0.5, target_names=["genuine", "forged"], digits=3))

    final = make_model().fit(X, y)          # refit on everything for deployment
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
