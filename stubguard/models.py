from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Word:
    """A word with its position and font."""
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    font: str = ""
    size: float = 0.0
    order: int = 0          # stream order, later = on top
    conf: float = 100.0     # OCR confidence; 100 for native text

    @property
    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.bottom - self.top)


@dataclass
class LineItem:
    label: str
    current: Optional[float] = None
    ytd: Optional[float] = None
    rate: Optional[float] = None
    hours: Optional[float] = None


@dataclass
class PayStub:
    employer: Optional[str] = None
    ein: Optional[str] = None
    employee: Optional[str] = None
    employee_id: Optional[str] = None
    work_state: Optional[str] = None
    pay_frequency: Optional[str] = None      # weekly | biweekly | semimonthly | monthly
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    pay_date: Optional[date] = None
    earnings: list[LineItem] = field(default_factory=list)
    # fit, ss, medicare, sit, k401, health or other:<label>
    deductions: dict[str, LineItem] = field(default_factory=dict)
    gross: Optional[LineItem] = None
    total_deductions: Optional[LineItem] = None
    net: Optional[LineItem] = None
    extraction_method: str = "text-layer"

    def pretax_current(self) -> float:
        return sum((self.deductions[k].current or 0.0) for k in ("k401", "health") if k in self.deductions)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("period_start", "period_end", "pay_date"):
            if d[k] is not None:
                d[k] = d[k].isoformat()
        return d


@dataclass
class Finding:
    check_id: str
    category: str        # math, statutory, ytd, dates, identity, forensics, ml
    status: str          # fail | warn | pass | skip
    weight: float        # how strongly a failure suggests tampering
    message: str
    detail: dict = field(default_factory=dict)


@dataclass
class Report:
    file: str
    risk_score: int                  # 0..100
    risk_band: str                   # low | review | high
    findings: list[Finding]
    stub: PayStub
    heuristic_score: float
    ml_probability: Optional[float]
    metrics: dict = field(default_factory=dict)

    @property
    def flagged(self) -> list[Finding]:
        order = {"fail": 0, "warn": 1}
        hits = [f for f in self.findings if f.status in order]
        # fails first; model verdict after concrete reasons
        return sorted(hits, key=lambda f: (order[f.status], f.category == "ml", -f.weight))

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "risk_score": self.risk_score,
            "risk_band": self.risk_band,
            "heuristic_score": round(self.heuristic_score, 4),
            "ml_probability": None if self.ml_probability is None else round(self.ml_probability, 4),
            "reasons": [asdict(f) for f in self.flagged],
            "all_checks": [asdict(f) for f in self.findings],
            "extracted": self.stub.to_dict(),
            "metrics": self.metrics,
        }
