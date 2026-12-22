"""Check a pay stub against employer payroll records (a simulated payroll data source).

Format: {ein: {"employer": name, "employees": {employee_id: {pay_date: {"gross", "net"}}}}}
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .models import Finding, PayStub

CID = "verify.employer_records"


class Registry:
    def __init__(self, data: dict):
        self.data = data

    @classmethod
    def load(cls, path: str | Path) -> "Registry":
        return cls(json.loads(Path(path).read_text()))

    @classmethod
    def from_truths(cls, truths: list[dict]) -> "Registry":
        data: dict = {}
        for t in truths:
            emp = data.setdefault(t["ein"], {"employer": t["employer"], "employees": {}})
            emp["employees"].setdefault(t["employee_id"], {})[t["pay_date"]] = {
                "gross": t["gross"], "net": t["net"]}
        return cls(data)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.data, indent=1, sort_keys=True))


def _f(status, weight, msg, **detail) -> Finding:
    return Finding(CID, "verification", status, weight, msg, detail)


def verify(stub: PayStub, registry: Optional[Registry]) -> Finding:
    if registry is None:
        return _f("skip", 0.0, "No employer data source connected")
    if not stub.ein:
        return _f("skip", 0.0, "No employer EIN on the document to look up")
    emp = registry.data.get(stub.ein)
    if emp is None:
        return _f("skip", 0.0, f"Employer {stub.ein} isn't covered by the payroll data source")
    if not stub.employee_id:
        return _f("warn", 0.3, "Couldn't read an employee ID, so the stub couldn't be matched to records")
    records = emp["employees"].get(stub.employee_id)
    if records is None:
        return _f("fail", 0.85, f"{emp['employer']} has no employee with ID {stub.employee_id} in its payroll")
    if not stub.pay_date or stub.pay_date.isoformat() not in records:
        when = stub.pay_date.strftime("%m/%d/%Y") if stub.pay_date else "the stated date"
        return _f("fail", 0.8, f"Employer records show no paycheck on {when} for this employee")
    rec = records[stub.pay_date.isoformat()]
    gross = stub.gross.current if stub.gross else None
    net = stub.net.current if stub.net else None
    ok_g = gross is not None and abs(gross - rec["gross"]) < 0.015
    ok_n = net is not None and abs(net - rec["net"]) < 0.015
    if ok_g and ok_n:
        return _f("pass", 0.97, "Gross and net pay match the employer's payroll records", record=rec)
    return _f("fail", 0.97,
              f"Employer records show gross ${rec['gross']:,.2f} and net ${rec['net']:,.2f} for this "
              f"paycheck; the document shows gross ${gross or 0:,.2f} and net ${net or 0:,.2f}",
              record=rec, shown={"gross": gross, "net": net})
