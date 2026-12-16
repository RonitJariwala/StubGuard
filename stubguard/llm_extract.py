"""Optional: extract fields from ANY pay stub layout with a vision LLM.

The regex parser in extract.py only understands layouts it was written for.
Real stubs come in thousands of layouts, so production systems use a vision
model for extraction and keep the checks deterministic.

CRITICAL: the model must TRANSCRIBE, never correct. LLMs like to fix arithmetic,
which would silently erase the exact inconsistencies we're trying to catch.

Requires:  pip install anthropic   and   ANTHROPIC_API_KEY in the environment.
Model:     STUBGUARD_LLM_MODEL (default below).

Privacy: pay stubs contain PII. For government deployments, run a local/on-prem
vision model instead and keep this same interface.
"""
from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

from .extract import DEDUCTION_SYNONYMS, match_key, parse_date
from .models import LineItem, PayStub

MODEL = os.environ.get("STUBGUARD_LLM_MODEL", "claude-sonnet-5-5")

PROMPT = """You are transcribing a pay stub for a fraud-review system.

Rules:
- Copy every number EXACTLY as printed. Never compute, correct, round, or infer.
  If the numbers on the document don't add up, transcribe them anyway - that
  inconsistency is what the reviewer needs to see.
- If a field is not printed, use null.
- Dates as MM/DD/YYYY. Amounts as plain numbers (no $ or commas).
- pay_frequency must be one of: weekly, biweekly, semimonthly, monthly, or null.
- work_state is the 2-letter code of the state where the employee works.

Return ONLY a JSON object, no prose and no code fences, with this shape:
{"employer": str|null, "ein": str|null, "employee": str|null, "work_state": str|null,
 "pay_frequency": str|null, "period_start": str|null, "period_end": str|null, "pay_date": str|null,
 "earnings": [{"label": str, "rate": num|null, "hours": num|null, "current": num|null, "ytd": num|null}],
 "deductions": [{"label": str, "current": num|null, "ytd": num|null}],
 "gross": {"current": num|null, "ytd": num|null},
 "total_deductions": {"current": num|null, "ytd": num|null},
 "net": {"current": num|null, "ytd": num|null}}"""

MEDIA = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
         ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


def stub_from_json(j: dict) -> PayStub:
    def item(label, d):
        return LineItem(label, d.get("current"), d.get("ytd")) if d else None

    s = PayStub(extraction_method="vision-llm")
    s.employer, s.ein, s.employee = j.get("employer"), j.get("ein"), j.get("employee")
    s.work_state = (j.get("work_state") or "").upper() or None
    s.pay_frequency = j.get("pay_frequency")
    for k in ("period_start", "period_end", "pay_date"):
        if j.get(k):
            setattr(s, k, parse_date(j[k]))
    s.earnings = [LineItem(e.get("label", ""), e.get("current"), e.get("ytd"), e.get("rate"), e.get("hours"))
                  for e in j.get("earnings") or []]
    for d in j.get("deductions") or []:
        key = match_key(d.get("label", ""), DEDUCTION_SYNONYMS) or f"other:{d.get('label', '')}"
        s.deductions[key] = LineItem(d.get("label", ""), d.get("current"), d.get("ytd"))
    s.gross = item("Gross", j.get("gross"))
    s.total_deductions = item("Total deductions", j.get("total_deductions"))
    s.net = item("Net", j.get("net"))
    return s


def llm_extract(path: str | Path) -> PayStub:
    import anthropic

    path = Path(path)
    media = MEDIA.get(path.suffix.lower())
    if not media:
        raise ValueError(f"Unsupported file type: {path.suffix}")
    data = base64.standard_b64encode(path.read_bytes()).decode()
    kind = "document" if media == "application/pdf" else "image"
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": [
            {"type": kind, "source": {"type": "base64", "media_type": media, "data": data}},
            {"type": "text", "text": PROMPT},
        ]}],
    )
    text = "".join(b.text for b in msg.content if b.type == "text")
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return stub_from_json(json.loads(text))
