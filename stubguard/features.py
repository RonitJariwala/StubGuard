"""Feature vector for the classifier. Layout details are left out on purpose."""

from __future__ import annotations

from . import constants as C
from .models import Finding, PayStub
from .rules import ALL_RULES, base_pay_line

STATUS_CODE = {"fail": 1.0, "warn": 0.5, "pass": 0.0, "skip": -1.0}

CHECK_IDS = [
    "math.earnings_sum",
    "math.hours_x_rate",
    "math.deductions_sum",
    "math.net_equation",
    "statutory.social_security_rate",
    "statutory.medicare_rate",
    "statutory.ss_medicare_ratio",
    "statutory.state_tax",
    "statutory.federal_tax",
    "ytd.periods_consistency",
    "ytd.net_equation",
    "ytd.not_below_current",
    "ytd.social_security_cap",
    "dates.pay_period",
    "identity.ein",
    "forensics.incremental_updates",
    "forensics.producer",
    "forensics.modified_after_creation",
    "forensics.text_over_text",
    "forensics.font_mismatch",
    "forensics.size_mismatch",
    "forensics.misaligned_amounts",
    "forensics.white_box_cover",
    "forensics.ela",
    "forensics.revision_diff",
]
PRODUCER_CATS = ["payroll", "browser", "editor", "wordproc", "unknown", "missing"]


def _ratio(a, b):
    return a / b if a is not None and b else None


def feature_names() -> list[str]:
    return (
        [f"chk:{c}" for c in CHECK_IDS]
        + [
            "num:net_rel_err",
            "num:ss_rate_dev",
            "num:med_rate_dev",
            "num:ss_med_ratio_dev",
            "num:ytd_periods_ratio",
            "num:fit_rate",
            "num:sit_rate",
            "num:coverage",
        ]
        + [
            "cnt:overlap",
            "cnt:off_font",
            "cnt:odd_size",
            "cnt:misaligned",
            "cnt:white_boxes",
            "cnt:eof",
            "cnt:revision_changes",
            "num:mod_gap_days",
        ]
        + [f"prod:{p}" for p in PRODUCER_CATS]
    )


def build_features(stub: PayStub, findings: list[Finding], metrics: dict) -> dict[str, float]:
    by_id = {f.check_id: f for f in findings}
    feats: dict[str, float] = {}
    for cid in CHECK_IDS:
        f = by_id.get(cid)
        feats[f"chk:{cid}"] = STATUS_CODE[f.status] if f else -1.0

    g = stub.gross.current if stub.gross else None
    ss = stub.deductions.get("ss")
    med = stub.deductions.get("medicare")
    fit = stub.deductions.get("fit")
    sit = stub.deductions.get("sit")

    def dev(x, target):
        return abs(x - target) if x is not None else -1.0

    net_err = -1.0
    if (
        g
        and stub.net
        and stub.net.current is not None
        and stub.total_deductions
        and stub.total_deductions.current is not None
    ):
        net_err = abs(stub.net.current - (g - stub.total_deductions.current)) / g
    feats["num:net_rel_err"] = min(net_err, 5.0)
    feats["num:ss_rate_dev"] = dev(_ratio(ss.current if ss else None, g), C.SS_RATE)
    feats["num:med_rate_dev"] = dev(_ratio(med.current if med else None, g), C.MEDICARE_RATE)
    feats["num:ss_med_ratio_dev"] = dev(
        _ratio(ss.current if ss else None, med.current if med else None), C.SS_RATE / C.MEDICARE_RATE
    )
    ytd_ratio = -1.0
    d = stub.pay_date or stub.period_end
    base = base_pay_line(stub)
    if base and base.current and base.ytd and d and stub.pay_frequency:
        n = max(1.0, d.timetuple().tm_yday / C.AVG_PERIOD_DAYS[stub.pay_frequency])
        ytd_ratio = min((base.ytd / base.current) / n, 10.0)
    feats["num:ytd_periods_ratio"] = ytd_ratio
    feats["num:fit_rate"] = _ratio(fit.current if fit else None, g) or -1.0
    feats["num:sit_rate"] = _ratio(sit.current if sit else None, g) or -1.0
    rule_ids = {r.__name__ for r in ALL_RULES}
    ran = [f for f in findings if f.category != "forensics" and f.status != "skip"]
    feats["num:coverage"] = len(ran) / max(1, len(rule_ids))

    feats["cnt:overlap"] = float(metrics.get("overlap_count", 0))
    feats["cnt:off_font"] = float(metrics.get("off_font", 0))
    feats["cnt:odd_size"] = float(metrics.get("odd_size", 0))
    feats["cnt:misaligned"] = float(metrics.get("misaligned", 0))
    feats["cnt:white_boxes"] = float(metrics.get("white_boxes", 0))
    feats["cnt:eof"] = float(metrics.get("eof_count", 1))
    feats["cnt:revision_changes"] = float(metrics.get("revision_changed_amounts", 0))
    gap = metrics.get("mod_gap_hours")
    feats["num:mod_gap_days"] = min(gap / 24, 365.0) if gap else 0.0
    cat = metrics.get("producer_category", "missing")
    for p in PRODUCER_CATS:
        feats[f"prod:{p}"] = 1.0 if cat == p else 0.0
    return feats


def vectorize(feats: dict[str, float]) -> list[float]:
    return [float(feats.get(n, -1.0)) for n in feature_names()]