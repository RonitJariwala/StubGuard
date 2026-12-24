"""Score a pay stub. CLI: python -m stubguard.analyze stub.pdf [--json]"""

from __future__ import annotations

import argparse
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from .bank import BankStatement
from .extract import extract, parse_number, visible_words
from .features import build_features, vectorize
from .forensics import run_forensics
from .models import Finding, Report
from .rules import run_rules
from .verify import Registry, verify

DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "models" / "stubguard_model.joblib"
WARN_FACTOR = 0.35  # warnings count at 35%
ML_BLEND = 0.5  # weight of the ML score
BANDS = [(70, "high"), (30, "review"), (0, "low")]


@lru_cache(maxsize=2)
def load_model(path: str | None = None):
    p = Path(path or os.environ.get("STUBGUARD_MODEL", DEFAULT_MODEL))
    if not p.exists():
        return None
    import joblib

    try:
        return joblib.load(p)
    except Exception as exc:  # e.g. sklearn version mismatch
        import warnings

        warnings.warn(f"Couldn't load the model ({exc}); scoring with rules and forensics only", stacklevel=2)
        return None


def heuristic_score(findings: list[Finding]) -> float:
    """Noisy-OR over failed checks."""
    p_clean = 1.0
    for f in findings:
        if f.status == "fail":
            p_clean *= 1 - f.weight
        elif f.status == "warn":
            p_clean *= 1 - f.weight * WARN_FACTOR
    return 1 - p_clean


def get_registry(registry=None) -> Registry | None:
    if isinstance(registry, Registry):
        return registry
    p = registry or os.environ.get("STUBGUARD_REGISTRY")
    return Registry.load(p) if p and Path(p).exists() else None


def analyze_file(
    path: str | Path, model_path: str | None = None, use_ml: bool = True, use_llm: bool = False, registry=None
) -> Report:
    """Run every check on a file and return a Report."""
    path = Path(path)
    stub, words = extract(path)
    from .bank import analyze_statement, looks_like_bank_statement

    if looks_like_bank_statement(words):
        return analyze_statement(path, words, "ocr" if "ocr" in stub.extraction_method else "text-layer")
    if use_llm:
        from .llm_extract import llm_extract

        method = stub.extraction_method
        stub = llm_extract(path)
        stub.extraction_method = f"vision-llm (+{method} forensics)"
    findings = run_rules(stub)
    f2, metrics = run_forensics(
        path,
        words,
        "ocr"
        if "ocr" in stub.extraction_method
        else "text-layer"
        if path.suffix.lower() == ".pdf" and len(words) >= 15
        else stub.extraction_method,
    )
    findings += f2

    feats = build_features(stub, findings, metrics)
    metrics["coverage"] = round(feats["num:coverage"], 2)
    heur = heuristic_score(findings)

    ml_p = None
    # model was trained on PDFs only
    bundle = (
        load_model(model_path)
        if use_ml and stub.extraction_method.startswith(("text-layer", "vision")) and path.suffix.lower() == ".pdf"
        else None
    )
    if bundle is not None:
        ml_p = float(bundle["model"].predict_proba([vectorize(feats)])[0][1])
        top = _top_ml_drivers(bundle, feats)
        findings.append(
            Finding(
                "ml.classifier",
                "ml",
                "fail" if ml_p >= 0.5 else "pass",
                round(ml_p, 3),
                f"Model trained on known forgeries rates this {ml_p:.0%} likely tampered",
                {"probability": ml_p, "top_signals": top},
            )
        )

    final = heur if ml_p is None else (1 - ML_BLEND) * heur + ML_BLEND * ml_p

    v = verify(stub, get_registry(registry))
    findings.append(v)
    if v.status == "fail":
        final = max(final, 0.9)
    elif v.status == "pass":
        # confirmed at the source; still review if edited
        edited = any(f.status == "fail" and f.category in ("math", "statutory", "ytd", "forensics") for f in findings)
        final = max(final * 0.25, 0.30 if edited else 0.0)
    metrics["verification"] = v.status
    metrics["features"] = feats
    metrics["doc_type"] = "pay_stub"

    score = round(final * 100)
    band = next(b for t, b in BANDS if score >= t)
    if metrics["coverage"] < 0.4 and band == "low":
        band = "review"
        findings.append(
            Finding(
                "extraction.coverage",
                "extraction",
                "warn",
                0.0,
                "Too few fields could be read to verify this document; review it manually or use the vision extractor",
                {},
            )
        )
    report = Report(str(path), score, band, findings, stub, heur, ml_p, metrics)
    metrics["highlights"] = highlights(report, words)
    metrics["coord_space"] = "image_pixels" if "ocr" in stub.extraction_method else "pdf_points"
    return report


# value each rule refers to, for highlighting
RULE_VALUE = {
    "math.net_equation": lambda s: s.net and s.net.current,
    "math.earnings_sum": lambda s: s.gross and s.gross.current,
    "math.deductions_sum": lambda s: s.total_deductions and s.total_deductions.current,
    "statutory.social_security_rate": lambda s: s.deductions.get("ss") and s.deductions["ss"].current,
    "statutory.medicare_rate": lambda s: s.deductions.get("medicare") and s.deductions["medicare"].current,
    "statutory.ss_medicare_ratio": lambda s: s.deductions.get("ss") and s.deductions["ss"].current,
    "statutory.state_tax": lambda s: s.deductions.get("sit") and s.deductions["sit"].current,
    "statutory.federal_tax": lambda s: s.deductions.get("fit") and s.deductions["fit"].current,
    "ytd.periods_consistency": lambda s: s.gross and s.gross.ytd,
    "verify.employer_records": lambda s: s.net and s.net.current,
    "ytd.net_equation": lambda s: s.net and s.net.ytd,
    "ytd.social_security_cap": lambda s: s.deductions.get("ss") and s.deductions["ss"].ytd,
}


def highlights(report: Report, words) -> list[dict]:
    """Boxes for the page preview, numbered like the reasons."""
    vis = visible_words(words)
    out = []
    for n, f in enumerate(report.flagged, start=1):
        boxes = list(f.detail.get("boxes") or [])
        if not boxes and f.check_id in RULE_VALUE:
            v = RULE_VALUE[f.check_id](report.stub)
            if isinstance(v, (int, float)):
                boxes = [
                    [w.x0, w.top, w.x1, w.bottom]
                    for w in vis
                    if (x := parse_number(w.text)) is not None and abs(x - v) < 0.005
                ][:2]
        for b in boxes:
            out.append({"n": n, "box": [round(c, 1) for c in b], "status": f.status})
    return out


def _top_ml_drivers(bundle, feats: dict, k: int = 4) -> list[str]:
    """Important model features that are active on this doc."""
    imp = bundle.get("importances") or {}
    active = [(n, imp.get(n, 0.0)) for n, v in feats.items() if imp.get(n, 0) > 0 and v not in (-1.0, 0.0)]
    return [n for n, _ in sorted(active, key=lambda t: -t[1])[:k]]


def format_report(r: Report) -> str:
    icon = {"low": "LOW", "review": "REVIEW", "high": "HIGH"}[r.risk_band]
    lines = [f"{Path(r.file).name}: risk {r.risk_score}/100 [{icon}]"]
    s = r.stub
    if isinstance(s, BankStatement):
        lines.append(
            f"  bank statement {s.period_start} to {s.period_end}, {len(s.txns)} transactions, "
            f"ending balance ${s.closing or 0:,.2f}"
        )
    elif s.gross and s.net:
        lines.append(
            f"  gross ${s.gross.current or 0:,.2f}  net ${s.net.current or 0:,.2f}  "
            f"pay date {s.pay_date}  state {s.work_state}  ({s.extraction_method})"
        )
    for f in r.flagged:
        lines.append(f"  [{f.status.upper():4}] {f.message}")
    if not r.flagged:
        lines.append("  No inconsistencies found.")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check pay stubs for signs of tampering")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", action="store_true", help="print full JSON reports")
    ap.add_argument("--no-ml", action="store_true", help="rules + forensics only")
    ap.add_argument("--model", default=None)
    ap.add_argument("--llm", action="store_true", help="extract fields with a vision LLM (any layout)")
    ap.add_argument("--registry", default=None, help="employer payroll records (JSON) to verify against")
    a = ap.parse_args(argv)
    for f in a.files:
        r = analyze_file(f, a.model, use_ml=not a.no_ml, use_llm=a.llm, registry=a.registry)
        print(json.dumps(r.to_dict(), indent=2, default=str) if a.json else format_report(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())