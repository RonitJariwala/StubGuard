"""Forensic checks: signs of how a file was made or edited."""

from __future__ import annotations

import io
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from . import constants as C
from .extract import overlapping_pairs, parse_number, visible_words
from .models import Finding, Word


def _f(cid, status, weight, msg, **detail) -> Finding:
    return Finding(cid, "forensics", status, weight, msg, detail)


def _box(w: Word) -> list[float]:
    return [round(w.x0, 1), round(w.top, 1), round(w.x1, 1), round(w.bottom, 1)]


def font_family(name: str) -> str:
    name = name.split("+", 1)[-1]  # drop subset prefix ABCDEF+
    name = re.split(r"[-,]", name)[0]  # drop -Bold, ,Italic
    return name.lower().replace("mt", "").replace("ps", "").strip()


def _pdf_date(s: str | None) -> datetime | None:
    if not s:
        return None
    m = re.match(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", str(s))
    if not m:
        return None
    parts = [int(p) if p else d for p, d in zip(m.groups(), (0, 1, 1, 0, 0, 0), strict=False)]
    try:
        return datetime(parts[0], parts[1], parts[2], parts[3], parts[4], parts[5])
    except ValueError:
        return None


def classify_producer(producer: str, creator: str) -> str:
    """Producer wins over Creator, since editors usually only rewrite Producer."""
    table = (
        ("editor", C.EDITOR_MARKERS),
        ("wordproc", C.WORDPROC_MARKERS),
        ("payroll", C.PAYROLL_MARKERS),
        ("browser", C.BROWSER_MARKERS),
    )

    def match(s: str):
        s = s.lower()
        return next((cat for cat, markers in table if any(m in s for m in markers)), None)

    p, c = match(producer or ""), match(creator or "")
    if p in ("editor", "wordproc"):
        return p
    return p or c or ("unknown" if (producer or creator).strip() else "missing")


def pdf_structure(path: str | Path) -> tuple[list[Finding], dict]:
    import pikepdf

    raw = Path(path).read_bytes()
    eof_count = len(re.findall(rb"%%EOF", raw))
    with pikepdf.open(str(path)) as pdf:
        info = {str(k): str(v) for k, v in pdf.docinfo.items()} if pdf.docinfo else {}
        has_xmp_history = False
        try:
            xmp = str(pdf.open_metadata())
            has_xmp_history = "stEvt:action" in xmp or "xmpMM:History" in xmp
        except Exception:
            pass
    producer, creator = info.get("/Producer", ""), info.get("/Creator", "")
    created, modified = _pdf_date(info.get("/CreationDate")), _pdf_date(info.get("/ModDate"))
    cat = classify_producer(producer, creator)
    gap_h = (modified - created).total_seconds() / 3600 if created and modified else None

    findings = []
    if eof_count > 1:
        findings.append(
            _f(
                "forensics.incremental_updates",
                "warn",
                0.25,
                f"File was saved {eof_count} times (incremental updates); the original "
                "version may differ from what is displayed",
                revisions=eof_count,
            )
        )
    else:
        findings.append(_f("forensics.incremental_updates", "pass", 0.25, "Single-save file"))

    if cat == "editor":
        findings.append(
            _f(
                "forensics.producer",
                "warn",
                0.3,
                f"Last written by a PDF editor ({producer or creator})",
                producer=producer,
            )
        )
    elif cat == "wordproc":
        findings.append(
            _f(
                "forensics.producer",
                "warn",
                0.25,
                f"Made with a word processor ({producer or creator}), not payroll software",
                producer=producer,
            )
        )
    elif cat == "missing":
        findings.append(_f("forensics.producer", "warn", 0.15, "No producer metadata (often stripped)"))
    else:
        findings.append(_f("forensics.producer", "pass", 0.3, f"Producer: {producer or creator} ({cat})"))

    if gap_h is not None and gap_h > 1:
        findings.append(
            _f(
                "forensics.modified_after_creation",
                "warn",
                0.2,
                f"Modified {gap_h:.0f} hours after it was created",
                hours=round(gap_h, 1),
            )
        )
    else:
        findings.append(_f("forensics.modified_after_creation", "pass", 0.2, "No later modification date"))
    if has_xmp_history:
        findings.append(_f("forensics.xmp_history", "warn", 0.2, "XMP edit history present"))

    metrics = {
        "eof_count": eof_count,
        "producer": producer,
        "creator": creator,
        "producer_category": cat,
        "mod_gap_hours": gap_h,
    }
    return findings, metrics


def previous_revision_bytes(raw: bytes) -> bytes | None:
    """First saved revision of an incrementally saved PDF, or None."""
    ends = [m.end() for m in re.finditer(rb"%%EOF\r?\n?", raw)]
    return raw[: ends[0]] if len(ends) >= 2 else None


def previous_revision_diff(path: str | Path) -> dict | None:
    """Compare amounts in the first saved revision with the current file."""
    import pdfplumber

    from .extract import words_from_pdf

    prev_raw = previous_revision_bytes(Path(path).read_bytes())
    if prev_raw is None:
        return None
    try:
        with pdfplumber.open(io.BytesIO(prev_raw)) as pdf:
            prev = pdf.pages[0].extract_words(use_text_flow=True)
    except Exception:
        return {"recoverable": False}
    is_amt = lambda t: parse_number(t) is not None and "." in t
    before = [w for w in prev if is_amt(w["text"])]
    after = [w for w in visible_words(words_from_pdf(path)) if is_amt(w.text)]
    changes, unmatched_after = [], list(after)
    for b in before:
        # same row and right edge = same field
        same = [a for a in unmatched_after if abs(a.top - b["top"]) < 3 and abs(a.x1 - b["x1"]) < 12]
        if same:
            a = same[0]
            unmatched_after.remove(a)
            if a.text != b["text"]:
                changes.append({"before": b["text"], "after": a.text, "box": _box(a)})
        else:
            changes.append({"before": b["text"], "after": None})
    changes += [{"before": None, "after": a.text, "box": _box(a)} for a in unmatched_after]
    return {"recoverable": True, "changes": changes}


def white_boxes_over_text(path: str | Path, words: list[Word]) -> list[dict]:
    """Filled white boxes drawn over text."""
    import pdfplumber

    hits = []
    with pdfplumber.open(str(path)) as pdf:
        rects = pdf.pages[0].rects
    for r in rects:
        col = r.get("non_stroking_color")
        if not r.get("fill") or col is None:
            continue
        vals = col if isinstance(col, (list, tuple)) else [col]
        if not vals or min(float(v) for v in vals) < 0.97:
            continue
        w, h = r["x1"] - r["x0"], r["bottom"] - r["top"]
        if w > 300 or h > 40:  # skip page backgrounds
            continue
        covered = [
            wd.text
            for wd in words
            if wd.x0 >= r["x0"] - 1 and wd.x1 <= r["x1"] + 1 and wd.top >= r["top"] - 1 and wd.bottom <= r["bottom"] + 1
        ]
        if covered:
            hits.append(
                {
                    "box": [round(r["x0"], 1), round(r["top"], 1), round(r["x1"], 1), round(r["bottom"], 1)],
                    "covered_text": covered[:4],
                }
            )
    return hits


def text_layer(words: list[Word]) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []
    pairs = overlapping_pairs(words)
    if pairs:
        ex = [
            f"'{b.text}' drawn over '{a.text}'" if b.order > a.order else f"'{a.text}' drawn over '{b.text}'"
            for a, b in pairs[:3]
        ]
        findings.append(
            _f(
                "forensics.text_over_text",
                "fail",
                0.9,
                f"{len(pairs)} place(s) where new text sits on top of existing text: " + "; ".join(ex),
                count=len(pairs),
                boxes=[_box(b if b.order > a.order else a) for a, b in pairs],
            )
        )
    else:
        findings.append(_f("forensics.text_over_text", "pass", 0.9, "No overlapping text"))

    vis = visible_words(words)
    nums = [w for w in vis if parse_number(w.text) is not None and "." in w.text]
    metrics = {"overlap_count": len(pairs), "numeric_tokens": len(nums)}
    if len(nums) < 6:
        return findings, metrics

    # typeface of amounts
    fam = Counter(font_family(w.font) for w in nums if w.font)
    off_font = []
    if fam:
        dominant, _ = fam.most_common(1)[0]
        off_font = [w for w in nums if w.font and font_family(w.font) != dominant]
    if off_font:
        findings.append(
            _f(
                "forensics.font_mismatch",
                "fail",
                0.75,
                f"{len(off_font)} amount(s) use a different typeface than the rest: "
                + ", ".join(f"{w.text} ({w.font})" for w in off_font[:3]),
                count=len(off_font),
                boxes=[_box(w) for w in off_font],
            )
        )
    else:
        findings.append(_f("forensics.font_mismatch", "pass", 0.75, "All amounts share one typeface"))

    # a size used by only one amount
    sizes = Counter(round(w.size, 1) for w in nums if w.size)
    odd_size = [w for w in nums if w.size and sizes[round(w.size, 1)] == 1]
    if odd_size:
        findings.append(
            _f(
                "forensics.size_mismatch",
                "warn",
                0.45,
                f"{len(odd_size)} amount(s) have a font size used nowhere else: "
                + ", ".join(f"{w.text} ({w.size}pt)" for w in odd_size[:3]),
                count=len(odd_size),
                boxes=[_box(w) for w in odd_size],
            )
        )
    else:
        findings.append(_f("forensics.size_mismatch", "pass", 0.45, "Amount font sizes are consistent"))

    # amounts should share column edges
    cols: list[list[float]] = []
    for x in sorted(w.x1 for w in nums):
        if cols and x - cols[-1][-1] <= 1.0:
            cols[-1].append(x)
        else:
            cols.append([x])
    centers = [median(c) for c in cols if len(c) >= 3]
    misaligned = []
    for w in nums:
        # within 5pt counts as the same column; summary boxes set slightly apart are their own layout
        near = [c for c in centers if abs(w.x1 - c) <= 5]
        if near and min(abs(w.x1 - c) for c in near) > 1.0:
            misaligned.append(w)
    if misaligned:
        findings.append(
            _f(
                "forensics.misaligned_amounts",
                "fail",
                0.6,
                f"{len(misaligned)} amount(s) are slightly off their column's alignment: "
                + ", ".join(w.text for w in misaligned[:3]),
                count=len(misaligned),
                boxes=[_box(w) for w in misaligned],
            )
        )
    else:
        findings.append(_f("forensics.misaligned_amounts", "pass", 0.6, "Amounts align to columns"))

    metrics.update(off_font=len(off_font), odd_size=len(odd_size), misaligned=len(misaligned))
    return findings, metrics


def error_level_analysis(image, words: list[Word], qualities=(70, 80, 90)) -> tuple[list[Finding], dict]:
    """Error level analysis around amounts. Experimental and easy to fool."""
    import numpy as np
    from PIL import Image, ImageChops

    rgb = image.convert("RGB")
    nums = [w for w in visible_words(words) if parse_number(w.text) is not None and "." in w.text]
    if len(nums) < 6:
        return [_f("forensics.ela", "skip", 0.0, "Too few amounts for ELA comparison")], {}
    flagged: dict[str, float] = {}
    for q in qualities:
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=q)
        ela = np.asarray(ImageChops.difference(rgb, Image.open(io.BytesIO(buf.getvalue()))).convert("L"), dtype=float)
        levels = [(w, float(ela[int(w.top) : int(w.bottom) + 1, int(w.x0) : int(w.x1) + 1].mean())) for w in nums]
        vals = np.array([v for _, v in levels])
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med))) or 1e-6
        for w, v in levels:
            z = (v - med) / (1.4826 * mad)
            if z > 5.0:
                flagged[w.text] = max(flagged.get(w.text, 0), round(z, 1))
    metrics = {"ela_outliers": len(flagged)}
    if flagged:
        return [
            _f(
                "forensics.ela",
                "warn",
                0.3,
                f"{len(flagged)} amount(s) show a different compression history than the rest of "
                "the page: " + ", ".join(list(flagged)[:3]),
                zscores=flagged,
            )
        ], metrics
    return [_f("forensics.ela", "pass", 0.3, "Compression is uniform across amounts")], metrics


def run_forensics(path: str | Path, words: list[Word], method: str) -> tuple[list[Finding], dict]:
    path = Path(path)
    findings, metrics = [], {}
    if path.suffix.lower() == ".pdf":
        f, m = pdf_structure(path)
        findings += f
        metrics.update(m)
        diff = previous_revision_diff(path)
        metrics["revision_changed_amounts"] = 0
        if diff and diff.get("recoverable"):
            ch = diff["changes"]
            metrics["revision_changed_amounts"] = len(ch)
            if ch:
                pairs = list(
                    dict.fromkeys(
                        f"{c['before']} became {c['after']}"
                        if c["before"] and c["after"]
                        else f"{c['after']} was added"
                        if c["after"]
                        else f"{c['before']} was removed"
                        for c in ch
                    )
                )
                findings.append(
                    _f(
                        "forensics.revision_diff",
                        "fail",
                        0.95,
                        "An earlier version saved inside this file shows different amounts: " + "; ".join(pairs[:4]),
                        changes=ch,
                        boxes=[c["box"] for c in ch if c.get("box")],
                    )
                )
            else:
                findings.append(
                    _f(
                        "forensics.revision_diff",
                        "pass",
                        0.95,
                        "Earlier saved version shows the same amounts (re-save only)",
                    )
                )
                # content unchanged, so the re-save is harmless
                for finding in findings:
                    if (
                        finding.check_id in ("forensics.incremental_updates", "forensics.modified_after_creation")
                        and finding.status == "warn"
                    ):
                        finding.status = "pass"
                        finding.message += " - content unchanged from the earlier version"
        if method == "text-layer":
            f, m = text_layer(words)
            findings += f
            metrics.update(m)
            boxes = white_boxes_over_text(path, words)
            metrics["white_boxes"] = len(boxes)
            # white box + text on top = cover and retype
            overlapped = {w.text for pair in overlapping_pairs(words) for w in pair}
            strong = [b for b in boxes if overlapped & set(b["covered_text"])]
            if strong:
                findings.append(
                    _f(
                        "forensics.white_box_cover",
                        "fail",
                        0.7,
                        f"{len(strong)} white box(es) hide text that was retyped on top, "
                        f"covering {', '.join(strong[0]['covered_text'])}",
                        covers=strong[:3],
                        boxes=[b["box"] for b in strong],
                    )
                )
            elif boxes:
                findings.append(
                    _f(
                        "forensics.white_box_cover",
                        "warn",
                        0.2,
                        f"{len(boxes)} small white box(es) behind text",
                        covers=boxes[:3],
                        boxes=[b["box"] for b in boxes],
                    )
                )
            else:
                findings.append(_f("forensics.white_box_cover", "pass", 0.7, "No covering boxes"))
    else:
        from PIL import Image

        f, m = error_level_analysis(Image.open(path), words)
        findings += f
        metrics.update(m)
    return findings, metrics