"""Turn a document into a structured PayStub.

Pipeline: words (with positions) -> lines -> labelled line items + header fields.

Native PDFs use the text layer (pdfplumber). Images and scanned PDFs use
Tesseract OCR. For messy real-world layouts, see llm_extract.py, which uses a
vision model and returns the same PayStub structure.
"""
from __future__ import annotations

import csv
import io
import re
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional

from .models import LineItem, PayStub, Word

NUM_RE = re.compile(r"^\(?-?\$?\d{1,3}(?:,\d{3})*(?:\.\d+)?\)?$|^\(?-?\$?\d+(?:\.\d+)?\)?$")
DATE_RE = r"(\d{1,2}/\d{1,2}/\d{2,4})"

# Label synonyms -> canonical key. Matching is done on normalised label text.
SUMMARY_SYNONYMS = {
    "gross": ["gross pay", "gross earnings", "total gross", "total earnings", "gross wages"],
    "net": ["net pay", "take home pay", "net amount", "net check"],
    "total_deductions": ["total deductions", "total withholdings", "total taxes & deductions",
                         "total taxes and deductions", "deductions total"],
}
DEDUCTION_SYNONYMS = {
    "fit": ["federal income tax", "fed withholding", "federal withholding", "fit", "fed income tax"],
    "ss": ["social security", "oasdi", "fica-ss", "fica ss", "soc sec", "social security tax"],
    "medicare": ["medicare", "fica-med", "fica med", "medicare tax"],
    "sit": ["state income tax", "state tax", "sit", "state withholding"],
    "k401": ["401(k)", "401k", "retirement 401(k)", "401k contrib"],
    "health": ["health insurance", "medical", "health ins", "medical/dental"],
}
EARNING_WORDS = ["regular", "overtime", "salary", "bonus", "holiday", "pto", "commission", "vacation"]
FREQ_PATTERNS = [
    ("semimonthly", r"semi[\s-]?monthly"),
    ("biweekly", r"bi[\s-]?weekly"),
    ("weekly", r"\bweekly\b"),
    ("monthly", r"\bmonthly\b"),
]


# --------------------------------------------------------------------------- words
def words_from_pdf(path: str | Path, page_no: int = 0) -> list[Word]:
    import pdfplumber

    with pdfplumber.open(str(path)) as pdf:
        page = pdf.pages[page_no]
        # use_text_flow keeps content-stream order, so text drawn on top of
        # other text (a classic edit) comes out as a separate, later word.
        raw = page.extract_words(use_text_flow=True, keep_blank_chars=False,
                                 extra_attrs=["fontname", "size"])
    return [
        Word(text=w["text"], x0=w["x0"], top=w["top"], x1=w["x1"], bottom=w["bottom"],
             font=w.get("fontname", ""), size=round(float(w.get("size", 0.0)), 2), order=i)
        for i, w in enumerate(raw)
    ]


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def words_from_image(image) -> list[Word]:
    """OCR a PIL image with the tesseract CLI (no Python binding needed)."""
    if not tesseract_available():
        raise RuntimeError("Tesseract is not installed; install it or use llm_extract.py")
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    out = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "6", "tsv"],
                         input=buf.getvalue(), capture_output=True, check=True)
    rows = csv.DictReader(io.StringIO(out.stdout.decode("utf-8", "replace")), delimiter="\t",
                          quoting=csv.QUOTE_NONE)
    words: list[Word] = []
    for i, r in enumerate(rows):
        text = (r.get("text") or "").strip()
        if not text or float(r.get("conf", -1)) < 0:
            continue
        x, y, w, h = (float(r[k]) for k in ("left", "top", "width", "height"))
        words.append(Word(text=text, x0=x, top=y, x1=x + w, bottom=y + h, size=h,
                          order=i, conf=float(r["conf"])))
    return words


# --------------------------------------------------------------------------- helpers
def parse_number(tok: str) -> Optional[float]:
    t = tok.strip()
    if not NUM_RE.match(t):
        return None
    neg = t.startswith("(") and t.endswith(")") or t.startswith("-")
    t = t.strip("()").replace("$", "").replace(",", "").lstrip("-")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def parse_date(s: str) -> Optional[date]:
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def iou(a: Word, b: Word) -> float:
    ix = max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0))
    iy = max(0.0, min(a.bottom, b.bottom) - max(a.top, b.top))
    inter = ix * iy
    union = a.area + b.area - inter
    return inter / union if union > 0 else 0.0


def overlapping_pairs(words: list[Word], thresh: float = 0.3) -> list[tuple[Word, Word]]:
    """Pairs of different tokens occupying the same spot (text drawn over text)."""
    pairs = []
    ws = sorted(words, key=lambda w: w.top)
    for i, a in enumerate(ws):
        for b in ws[i + 1:]:
            if b.top > a.bottom:
                break
            if a.text != b.text and iou(a, b) > thresh:
                pairs.append((a, b))
    return pairs


def visible_words(words: list[Word]) -> list[Word]:
    """Drop words that are covered by a later-drawn overlapping word.

    This approximates what a human sees on screen, which is what the forger
    wanted the caseworker to read.
    """
    hidden = set()
    for a, b in overlapping_pairs(words):
        hidden.add(id(a) if a.order < b.order else id(b))
    return [w for w in words if id(w) not in hidden]


def group_lines(words: Iterable[Word], tol: Optional[float] = None) -> list[list[Word]]:
    ws = sorted(words, key=lambda w: (w.top, w.x0))
    lines: list[list[Word]] = []
    for w in ws:
        h = max(1.0, w.bottom - w.top)
        t = tol if tol is not None else max(2.0, 0.45 * h)
        if lines and abs(lines[-1][0].top - w.top) <= t:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(l, key=lambda w: w.x0) for l in lines]


def split_segments(line: list[Word], gap: float = 18.0) -> list[list[Word]]:
    """Split a line into columns separated by large horizontal gaps."""
    segs, cur = [], [line[0]]
    for prev, w in zip(line, line[1:]):
        if w.x0 - prev.x1 > gap:
            segs.append(cur)
            cur = [w]
        else:
            cur.append(w)
    segs.append(cur)
    return segs


def norm_label(s: str) -> str:
    s = s.lower().replace(":", " ").replace("$", " ")
    return re.sub(r"\s+", " ", s).strip()


def match_key(label: str, table: dict[str, list[str]]) -> Optional[str]:
    lab = norm_label(label)
    for key, syns in table.items():
        for syn in syns:
            if lab == syn or lab.startswith(syn + " "):
                return key
    return None


# --------------------------------------------------------------------------- parsing
def parse_words(words: list[Word], method: str = "text-layer") -> PayStub:
    stub = PayStub(extraction_method=method)
    words = visible_words(words)
    lines = group_lines(words)

    for line in lines:
        label_toks, nums = [], []
        for w in line:
            v = parse_number(w.text)
            (nums if v is not None else label_toks).append(v if v is not None else w.text)
        label = " ".join(label_toks)
        _parse_header(stub, line)
        if not nums or not label:
            continue

        item = LineItem(label=label.strip(": "))
        if len(nums) >= 2:
            item.current, item.ytd = nums[-2], nums[-1]
        else:
            item.current = nums[-1]
        if len(nums) >= 4:
            item.rate, item.hours = nums[0], nums[1]

        key = match_key(label, SUMMARY_SYNONYMS)
        if key:
            setattr(stub, key, item)
            continue
        key = match_key(label, DEDUCTION_SYNONYMS)
        if key:
            stub.deductions[key] = item
            continue
        lab = norm_label(label)
        if any(lab.startswith(e) for e in EARNING_WORDS):
            stub.earnings.append(item)
    return stub


def _parse_header(stub: PayStub, line: list[Word]) -> None:
    for seg in split_segments(line):
        text = " ".join(w.text for w in seg)
        low = text.lower()
        if stub.pay_date is None:
            m = re.search(r"(?:pay|check|deposit)\s+date\s*:?\s*" + DATE_RE, low)
            if m:
                stub.pay_date = parse_date(m.group(1))
        m = re.search(r"period[^0-9]*" + DATE_RE + r"\s*(?:-|to|through|thru)\s*" + DATE_RE, low)
        if m:
            stub.period_start, stub.period_end = parse_date(m.group(1)), parse_date(m.group(2))
        m = re.search(r"period\s+(?:beginning|start)\s*:?\s*" + DATE_RE, low)
        if m:
            stub.period_start = parse_date(m.group(1))
        m = re.search(r"period\s+(?:ending|end)\s*:?\s*" + DATE_RE, low)
        if m:
            stub.period_end = parse_date(m.group(1))
        if stub.pay_frequency is None and re.search(r"freq|schedule|frequency", low):
            for name, pat in FREQ_PATTERNS:
                if re.search(pat, low):
                    stub.pay_frequency = name
                    break
        m = re.search(r"\b(?:work\s+)?state\s*:\s*([A-Z]{2})\b", text, flags=re.I)
        if m and stub.work_state is None:
            stub.work_state = m.group(1).upper()
        m = re.search(r"\bEIN\s*:?\s*(\d{2}-\d{7})\b", text, flags=re.I)
        if m:
            stub.ein = m.group(1)
        m = re.search(r"\bemployee(?:\s+name)?\s*:\s*(.+)$", text, flags=re.I)
        if m and stub.employee is None:
            stub.employee = m.group(1).strip()
        m = re.search(r"\bemployer\s*:\s*(.+)$", text, flags=re.I)
        if m and stub.employer is None:
            stub.employer = m.group(1).strip()


def extract(path: str | Path) -> tuple[PayStub, list[Word]]:
    """Extract from a PDF (text layer, falling back to OCR) or an image."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        words = words_from_pdf(path)
        if len(words) >= 15:
            return parse_words(words, "text-layer"), words
        # Scanned PDF: rasterise then OCR
        import pypdfium2 as pdfium
        img = pdfium.PdfDocument(str(path))[0].render(scale=300 / 72).to_pil()
        words = words_from_image(img)
        return parse_words(words, "ocr"), words
    from PIL import Image
    words = words_from_image(Image.open(path))
    return parse_words(words, "ocr"), words
