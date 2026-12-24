"""Extract pay stub fields from PDFs and images."""

from __future__ import annotations

import csv
import io
import itertools
import re
import shutil
import subprocess
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from .constants import US_STATES
from .models import LineItem, PayStub, Word

MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
# One capture group, used by the pay stub and bank statement readers.
DATE_RE = (
    r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    + MONTHS
    + r"\s+\d{1,2},?\s+\d{4}|\d{1,2}[ -]"
    + MONTHS
    + r"[ -]\d{2,4})"
)
DATE_FORMATS = [
    "%m/%d/%Y",
    "%m/%d/%y",
    "%m-%d-%Y",
    "%m-%d-%y",
    "%Y-%m-%d",
    "%b %d %Y",
    "%B %d %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d %b %y",
    "%d-%b-%Y",
    "%d-%b-%y",
]

# Label patterns, checked in order; the first match wins.
LABELS = [
    (
        "total_deductions",
        r"\btotal (deductions?|withholdings?|taxes( (and|&) deductions)?)\b|\bdeductions? total\b|^deductions?$",
    ),
    ("gross", r"\bgross\b|^total earnings$|\bearnings total\b"),
    ("net", r"\bnet\b|\btake ?home\b"),
    ("ss", r"social security|\bsoc sec\b|\boasdi\b|\bfica ss\b|\bss tax\b"),
    ("medicare", r"\bmedicare\b|\bfica med\b|\bmed tax\b"),
    ("fit", r"\bfed(eral)?\b|\bfit\b|\bfwt\b"),
    ("sit", r"\bstate( income)?( tax| w ?h| withholding)\b|\bsit\b|\bswt\b|^[a-z]{2} (sit|swt|wh)\b"),
    ("k401", r"\b40[13] ?\(?[kb]\)?|\bretirement\b|\bdeferral\b"),
    ("health", r"\bmedical\b|\bdental\b|\bvision\b|\bhealth\b|\bhsa\b|\bfsa\b|\binsurance\b|\bins\b"),
]
NOT_STATE_TAX = r"\b(sdi|sui|fli|pfl|disability|unemployment)\b"
EARNINGS = r"^(regular|reg|overtime|ot|salary|sal|bonus|holiday|pto|commission|vacation|sick|hourly|wages|shift)\b"
DEDUCTION_KEYS = {"fit", "ss", "medicare", "sit", "k401", "health"}
# Column headers: what each column holds, and the words that name it.
HEADERS: list[tuple[str, list[tuple[str, ...]]]] = [
    ("ytd", [("year", "to", "date"), ("yeartodate",), ("ytd",)]),
    ("current", [("this", "period"), ("current", "period"), ("thisperiod",), ("current",), ("amount",)]),
    ("rate", [("rate",)]),
    ("hours", [("hours",), ("hrs",), ("units",)]),
]
SECTION_WORDS = {
    "deductions": "deductions",
    "deduction": "deductions",
    "withholdings": "deductions",
    "taxes": "deductions",
    "earnings": "earnings",
    "description": "earnings",
    "pay": "earnings",
}
FREQ_PATTERNS = [
    ("semimonthly", r"semi[\s-]?monthly|twice a month"),
    ("biweekly", r"bi[\s-]?weekly|every (two|2) weeks|fortnightly"),
    ("weekly", r"\bweekly\b"),
    ("monthly", r"\bmonthly\b"),
]
YTD_ROW = r"^(year to date|ytd)( totals?)?\s*"

# Kept for the vision extractor, which maps free-text labels to the same keys.
DEDUCTION_SYNONYMS: dict[str, list[str]] = {k: [] for k in DEDUCTION_KEYS}


def words_from_pdf(path: str | Path, page_no: int = 0) -> list[Word]:
    import pdfplumber

    with pdfplumber.open(str(path)) as pdf:
        page = pdf.pages[page_no]
        # keep stream order so overlaid text stays a separate word
        raw = page.extract_words(use_text_flow=True, keep_blank_chars=False, extra_attrs=["fontname", "size"])
    return [
        Word(
            text=w["text"],
            x0=w["x0"],
            top=w["top"],
            x1=w["x1"],
            bottom=w["bottom"],
            font=w.get("fontname", ""),
            size=round(float(w.get("size", 0.0)), 2),
            order=i,
        )
        for i, w in enumerate(raw)
    ]


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def words_from_image(image) -> list[Word]:
    """OCR via the tesseract CLI."""
    if not tesseract_available():
        raise RuntimeError("Tesseract is not installed; install it or use llm_extract.py")
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    out = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "6", "tsv"], input=buf.getvalue(), capture_output=True, check=True
    )
    rows = csv.DictReader(io.StringIO(out.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE)
    words: list[Word] = []
    for i, r in enumerate(rows):
        text = (r.get("text") or "").strip()
        if not text or float(r.get("conf", -1)) < 0:
            continue
        x, y, w, h = (float(r[k]) for k in ("left", "top", "width", "height"))
        words.append(Word(text=text, x0=x, top=y, x1=x + w, bottom=y + h, size=h, order=i, conf=float(r["conf"])))
    return words


def parse_number(tok: str) -> float | None:
    """Amounts like 1,234.56, $1,234.56, (1,234.56), -1,234.56 or 1,234.56- (negative)."""
    t = tok.strip()
    if not any(ch.isdigit() for ch in t):
        return None
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg, t = True, t[1:-1]
    t = t.replace("$", "")
    if t.endswith("-"):
        neg, t = True, t[:-1]
    if t.startswith("-"):
        neg, t = True, t[1:]
    if not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?|\d+(\.\d+)?", t):
        return None
    v = float(t.replace(",", ""))
    return -v if neg else v


def parse_date(s: str) -> date | None:
    s = re.sub(r"\s+", " ", s.strip().replace(",", " ").replace(".", ""))
    s = re.sub(r"\bsept\b", "sep", s, flags=re.I)
    for fmt in DATE_FORMATS:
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
    """Pairs of different words in the same spot."""
    pairs = []
    ws = sorted(words, key=lambda w: w.top)
    for i, a in enumerate(ws):
        for b in ws[i + 1 :]:
            if b.top > a.bottom:
                break
            if a.text != b.text and iou(a, b) > thresh:
                pairs.append((a, b))
    return pairs


def visible_words(words: list[Word]) -> list[Word]:
    """Drop words covered by text drawn on top of them."""
    hidden = set()
    for a, b in overlapping_pairs(words):
        hidden.add(id(a) if a.order < b.order else id(b))
    return [w for w in words if id(w) not in hidden]


def group_lines(words: Iterable[Word], tol: float | None = None) -> list[list[Word]]:
    ws = sorted(words, key=lambda w: (w.top, w.x0))
    lines: list[list[Word]] = []
    for w in ws:
        h = max(1.0, w.bottom - w.top)
        t = tol if tol is not None else max(2.0, 0.45 * h)
        if lines and abs(lines[-1][0].top - w.top) <= t:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def split_segments(line: list[Word], gap: float = 18.0) -> list[list[Word]]:
    """Split a line into columns separated by large horizontal gaps."""
    segs, cur = [], [line[0]]
    for prev, w in itertools.pairwise(line):
        if w.x0 - prev.x1 > gap:
            segs.append(cur)
            cur = [w]
        else:
            cur.append(w)
    segs.append(cur)
    return segs


def norm_label(s: str) -> str:
    s = s.lower().replace("w/h", "wh").replace("&", " & ")
    s = re.sub(r"[^a-z0-9()& ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def classify_label(label: str) -> str | None:
    """Map a printed label to a field key, or None."""
    lab = norm_label(label)
    if not lab or re.search(r"\b(id|ein|fein|no|number)$", lab):
        return None
    if re.search(EARNINGS, lab):
        return "earning"
    for key, pat in LABELS:
        if re.search(pat, lab):
            if key == "sit" and re.search(NOT_STATE_TAX, lab):
                return None
            return key
    return None


def match_key(label: str, table: dict[str, list[str]]) -> str | None:
    key = classify_label(label)
    return key if key in table else None


def _header_columns(line: list[Word]) -> list[dict]:
    """Columns named on a table header line, with their x-extent and section."""
    tokens = [(w, re.sub(r"[^a-z]", "", w.text.lower())) for w in line]
    cols: list[dict] = []
    section = None
    i = 0
    while i < len(tokens):
        word = tokens[i][1]
        if word in SECTION_WORDS:
            section = {"name": SECTION_WORDS[word], "x0": tokens[i][0].x0}
        for kind, phrases in HEADERS:
            hit = next((p for p in phrases if tuple(t for _, t in tokens[i : i + len(p)]) == p), None)
            if hit:
                ws = [w for w, _ in tokens[i : i + len(hit)]]
                cols.append({"kind": kind, "x0": ws[0].x0, "x1": ws[-1].x1, "section": section})
                i += len(hit)
                break
        else:
            i += 1
    return cols if any(c["kind"] in ("current", "ytd") for c in cols) else []


def _items(line: list[Word]) -> list[tuple[list[Word], list[tuple[Word, float]]]]:
    """Split a line into label-then-numbers groups, so side-by-side tables read correctly."""
    groups: list[tuple[list[Word], list[tuple[Word, float]]]] = []
    label: list[Word] = []
    nums: list[tuple[Word, float]] = []
    for w in line:
        v = parse_number(w.text)
        if v is None:
            if nums:
                groups.append((label, nums))
                label, nums = [], []
            label.append(w)
        else:
            nums.append((w, v))
    if label or nums:
        groups.append((label, nums))
    return groups


def _by_column(nums, cols, x_from: float, x_to: float) -> dict:
    """Assign each number to the header column it sits under."""
    region = [c for c in cols if c["x1"] > x_from and c["x0"] < x_to]
    out: dict = {}
    for w, v in nums:
        mid = (w.x0 + w.x1) / 2
        best = min(region, key=lambda c: min(abs(c["x1"] - w.x1), abs((c["x0"] + c["x1"]) / 2 - mid)), default=None)
        if best and min(abs(best["x1"] - w.x1), abs((best["x0"] + best["x1"]) / 2 - mid)) < 45:
            out.setdefault(best["kind"], v)
    return out


def _section(cols, x: float) -> str | None:
    starts = sorted({(c["section"]["x0"], c["section"]["name"]) for c in cols if c["section"]})
    name = None
    for x0, n in starts:
        if x0 <= x + 2:
            name = n
    return name


def parse_words(words: list[Word], method: str = "text-layer") -> PayStub:
    stub = PayStub(extraction_method=method)
    lines = group_lines(visible_words(words))
    cols: list[dict] = []
    header_lines = set()

    for li, line in enumerate(lines):
        _parse_header(stub, line)
        found = _header_columns(line) if all(parse_number(w.text) is None for w in line) else []
        if found:
            cols = found
            header_lines.add(li)
            continue
        groups = _items(line)
        ytd_row = bool(
            groups and groups[0][0] and re.match(YTD_ROW, norm_label(" ".join(w.text for w in groups[0][0])))
        )
        for gi, (label_words, nums) in enumerate(groups):
            if not label_words or not nums:
                continue
            text = " ".join(w.text for w in label_words)
            if gi == 0 and ytd_row:
                text = re.sub(YTD_ROW, "", norm_label(text))
            key = classify_label(text)
            nxt = groups[gi + 1][0][0].x0 if gi + 1 < len(groups) and groups[gi + 1][0] else float("inf")
            vals = _by_column(nums, cols, label_words[0].x0, nxt) if cols else {}
            if not vals:  # no usable headers: read by position
                ns = [v for _, v in nums]
                vals = {"current": ns[-2], "ytd": ns[-1]} if len(ns) >= 2 else {"current": ns[-1]}
                if len(ns) >= 4:
                    vals.update(rate=ns[0], hours=ns[1])
            if ytd_row:
                vals = {"ytd": vals.get("current", vals.get("ytd"))}
            item = LineItem(
                label=text.strip(": "),
                current=vals.get("current"),
                ytd=vals.get("ytd"),
                rate=vals.get("rate"),
                hours=vals.get("hours"),
            )
            section = _section(cols, label_words[0].x0) if cols else None
            if key in DEDUCTION_KEYS or key == "total_deductions" or (key is None and section == "deductions"):
                item.current = abs(item.current) if item.current is not None else None
                item.ytd = abs(item.ytd) if item.ytd is not None else None
            if key in ("gross", "net", "total_deductions"):
                old = getattr(stub, key)
                if old and ytd_row:
                    old.ytd = item.ytd
                elif not old or old.current is None:
                    if old and old.ytd is not None and item.ytd is None:
                        item.ytd = old.ytd
                    setattr(stub, key, item)
            elif key in DEDUCTION_KEYS:
                stub.deductions.setdefault(key, item)
            elif key == "earning":
                stub.earnings.append(item)
            elif key is None and section == "deductions" and item.current is not None:
                stub.deductions[f"other:{item.label}"] = item

    _labels_above_values(stub, lines, header_lines)
    return stub


def _labels_above_values(stub: PayStub, lines: list[list[Word]], header_lines: set) -> None:
    """Summary boxes often print 'Net Pay' with the amount underneath it."""
    for li, line in enumerate(lines):
        if li in header_lines:
            continue
        for seg in split_segments(line):
            if any(parse_number(w.text) is not None for w in seg):
                continue
            label = " ".join(w.text for w in seg)
            key = classify_label(label)
            if key not in ("gross", "net", "total_deductions"):
                continue
            old = getattr(stub, key)
            if old and old.current is not None:
                continue
            x0, x1 = seg[0].x0, seg[-1].x1
            for below in lines[li + 1 : li + 3]:
                hits = [
                    (w, v)
                    for w in below
                    if (v := parse_number(w.text)) is not None and w.x1 >= x0 - 30 and w.x0 <= x1 + 30
                ]
                if hits:
                    _w, v = min(hits, key=lambda h: abs((h[0].x0 + h[0].x1) / 2 - (x0 + x1) / 2))
                    v = abs(v) if key == "total_deductions" else v
                    setattr(stub, key, LineItem(label, v, old.ytd if old else None))
                    break


def _name(raw: str) -> str:
    """'Doe, Jane Q.' becomes 'Jane Q. Doe'."""
    raw = raw.strip()
    if raw.count(",") == 1:
        last, first = (p.strip() for p in raw.split(","))
        if first and last:
            return f"{first} {last}"
    return raw


def _parse_header(stub: PayStub, line: list[Word]) -> None:
    for seg in split_segments(line):
        text = " ".join(w.text for w in seg)
        low = text.lower()
        if stub.pay_date is None:
            m = re.search(r"(?:pay|check|deposit|advice|payment)\s*date\s*:?\s*" + DATE_RE, low)
            if m:
                stub.pay_date = parse_date(m.group(1))
        m = re.search(r"period(?:\s+dates?)?\s*:?\s*" + DATE_RE + r"\s*(?:-|–|—|to|through|thru)\s*" + DATE_RE, low)
        if m:
            stub.period_start, stub.period_end = parse_date(m.group(1)), parse_date(m.group(2))
        m = re.search(r"period\s+(?:beginning|begin|start(?:ing)?)\s*:?\s*" + DATE_RE, low)
        if m:
            stub.period_start = parse_date(m.group(1))
        m = re.search(r"period\s+(?:ending|end)\s*:?\s*" + DATE_RE, low)
        if m:
            stub.period_end = parse_date(m.group(1))
        if stub.pay_frequency is None and re.search(r"freq|schedule|frequency|pay cycle", low):
            stub.pay_frequency = next((name for name, pat in FREQ_PATTERNS if re.search(pat, low)), None)
        if stub.work_state is None:
            m = re.search(
                r"\b(?:work|tax(?:ing)?|resident|withholding)?\s*state\s*:\s*([A-Za-z]{2})\b", text, flags=re.I
            )
            if m and m.group(1).upper() in US_STATES:
                stub.work_state = m.group(1).upper()
            elif re.search(r"work location\s*:", low):
                found = [t for t in re.findall(r"\b([A-Z]{2})\b", text) if t in US_STATES]
                stub.work_state = found[-1] if found else None
        m = re.search(
            r"\b(?:fein|ein|federal\s+id|fed\s+id|employer\s+id(?:entification)?(?:\s+(?:no|number))?)"
            r"\.?\s*(?:#|no\.?|number)?\s*:?\s*(\d{2}-\d{7})\b",
            text,
            flags=re.I,
        )
        if m:
            stub.ein = m.group(1)
        if stub.employee_id is None:
            m = re.search(
                r"\b(?:employee|emp|empl)\.?\s*(?:id|#|no\.?|number)\s*:?\s*(\d{3,})\b", text, flags=re.I
            ) or re.search(r"^\s*id\s*:?\s*(\d{4,})\b", text, flags=re.I)
            if m:
                stub.employee_id = m.group(1)
        m = re.search(r"^(?:employee(?:\s+name)?|name)\s*:\s*(.+)$", text, flags=re.I)
        if m and stub.employee is None:
            stub.employee = _name(m.group(1))
        m = re.search(r"\bemployer\s*:\s*(.+)$", text, flags=re.I)
        if m and stub.employer is None:
            stub.employer = m.group(1).strip()


def extract(path: str | Path) -> tuple[PayStub, list[Word]]:
    """Extract from a PDF (OCR fallback) or an image."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        words = words_from_pdf(path)
        if len(words) >= 15:
            return parse_words(words, "text-layer"), words
        # scanned PDF
        import pypdfium2 as pdfium

        img = pdfium.PdfDocument(str(path))[0].render(scale=300 / 72).to_pil()
        words = words_from_image(img)
        return parse_words(words, "ocr"), words
    from PIL import Image

    words = words_from_image(Image.open(path))
    return parse_words(words, "ocr"), words