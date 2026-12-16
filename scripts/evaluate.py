"""Evaluate rules-only, ML-only and blended scoring.

    python scripts/evaluate.py --features data/features.csv --report reports/evaluation.md

1. Stratified split: overall metrics, recall per forgery type, false positives
   per genuine variant (do benign re-saves get flagged?).
2. Leave-one-forgery-type-out: train WITHOUT one forgery family, test on it.
   This is the honest number - real fraudsters won't use your synthetic recipes.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402

from scripts.train import make_model  # noqa: E402
from stubguard.analyze import ML_BLEND  # noqa: E402
from stubguard.features import feature_names  # noqa: E402

REVIEW, HIGH = 0.30, 0.70


def scores(df_tr, df_te, names):
    m = make_model().fit(df_tr[names].values, df_tr["label"].values)
    ml = m.predict_proba(df_te[names].values)[:, 1]
    heur = df_te["heuristic"].values
    return {"rules+forensics": heur, "ml": ml, "blended": (1 - ML_BLEND) * heur + ML_BLEND * ml}


def summary(y, s, thr):
    pred = s >= thr
    return {"auc": roc_auc_score(y, s), "precision": precision_score(y, pred, zero_division=0),
            "recall": recall_score(y, pred), "f1": f1_score(y, pred), "fpr": float(pred[y == 0].mean())}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="data/features.csv")
    ap.add_argument("--report", default="reports/evaluation.md")
    a = ap.parse_args(argv)
    df = pd.read_csv(a.features).fillna({"variant": "", "tells": ""})
    names = feature_names()
    out = ["# StubGuard evaluation", "",
           f"Dataset: {len(df)} synthetic documents "
           f"({(df.label == 0).sum()} genuine, {(df.label == 1).sum()} forged).", ""]

    # ---- 1. stratified split
    tr, te = train_test_split(df, test_size=0.3, stratify=df["kind"], random_state=1)
    S = scores(tr, te, names)
    y = te["label"].values
    out += ["## 1. Held-out split (30%)", "",
            "Threshold = 'flag for review' (score >= 30).", "",
            "| Scorer | ROC AUC | Precision | Recall | F1 | False-positive rate |",
            "|---|---|---|---|---|---|"]
    for k, s in S.items():
        r = summary(y, s, REVIEW)
        out.append(f"| {k} | {r['auc']:.3f} | {r['precision']:.3f} | {r['recall']:.3f} | "
                   f"{r['f1']:.3f} | {r['fpr']:.3f} |")
    out += ["", "### Recall by forgery type (blended, score >= 30 / >= 70)", "",
            "| Forgery type | n | Flagged for review | Rated high |", "|---|---|---|---|"]
    b = S["blended"]
    for kind in sorted(te.loc[te.label == 1, "kind"].unique()):
        mask = (te["kind"] == kind).values
        out.append(f"| {kind} | {mask.sum()} | {np.mean(b[mask] >= REVIEW):.1%} | "
                   f"{np.mean(b[mask] >= HIGH):.1%} |")
    out += ["", "### False positives by genuine variant (blended)", "",
            "| Genuine variant | n | Flagged for review | Rated high |", "|---|---|---|---|"]
    for v in sorted(te.loc[te.label == 0, "variant"].unique()):
        mask = ((te["label"] == 0) & (te["variant"] == v)).values
        out.append(f"| {v} | {mask.sum()} | {np.mean(b[mask] >= REVIEW):.1%} | "
                   f"{np.mean(b[mask] >= HIGH):.1%} |")
    careful = te[(te.kind == "regen_careful")]
    if len(careful):
        m = (te.kind == "regen_careful").values
        out += ["", "### regen_careful: detection depends on leftover tells", "",
                "| Tells present | n | Flagged for review |", "|---|---|---|"]
        for t in sorted(careful["tells"].unique()):
            mm = m & (te["tells"] == t).values
            out.append(f"| {t} | {mm.sum()} | {np.mean(b[mm] >= REVIEW):.1%} |")

    # ---- 2. leave-one-forgery-type-out
    out += ["", "## 2. Leave-one-forgery-type-out", "",
            "The model never sees the held-out forgery family during training. "
            "Rules+forensics don't train, so their numbers show what generalises by construction.", "",
            "| Held-out type | Rules+forensics recall | ML recall | Blended recall | Blended FPR |",
            "|---|---|---|---|---|"]
    gen = df[df.label == 0]
    g_tr, g_te = train_test_split(gen, test_size=0.3, random_state=2)
    for kind in sorted(df.loc[df.label == 1, "kind"].unique()):
        train = pd.concat([g_tr, df[(df.label == 1) & (df.kind != kind)]])
        test = pd.concat([g_te, df[df.kind == kind]])
        S2 = scores(train, test, names)
        yt = test["label"].values
        rec = {k: np.mean(s[yt == 1] >= REVIEW) for k, s in S2.items()}
        fpr = np.mean(S2["blended"][yt == 0] >= REVIEW)
        out.append(f"| {kind} | {rec['rules+forensics']:.1%} | {rec['ml']:.1%} | "
                   f"{rec['blended']:.1%} | {fpr:.1%} |")

    out += ["", "## Caveats", "",
            "- All documents are synthetic, from three templates. Real pay stubs vary far more; "
            "expect lower numbers on real data until you validate on it.",
            "- regen_careful forgeries with no tells are close to undetectable from the document "
            "alone. That ceiling is the argument for verifying income at the source.",
            "- The score is for triage: route high scores to a human, never auto-deny."]
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
