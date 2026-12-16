"""StubGuard reviewer app. Run with: streamlit run app.py"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

from stubguard import feedback
from stubguard.analyze import analyze_file
from stubguard.crosscheck import paychecks_vs_deposits
from stubguard.forensics import previous_revision_bytes

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
INK, RULE, MUTED = "#1C2733", "#D5DCE4", "#5B6876"
BLUE = "#2F5B88"
BAND = {
    "low": ("#2F7A57", "Low", "No signs of tampering found",
            "The numbers are consistent and nothing suggests the file was altered. Process normally."),
    "review": ("#A86B12", "Review", "Some checks did not pass",
               "Ask for another recent pay stub or confirm income with the employer before deciding."),
    "high": ("#B0302A", "High", "Strong signs this document was altered",
             "Confirm income directly with the employer. Do not rely on this document alone."),
}
MARK = {"fail": "#B0302A", "warn": "#A86B12", "orig": BLUE}
KIND = {"math": "Arithmetic", "statutory": "Tax rules", "ytd": "Year-to-date totals", "dates": "Dates",
        "identity": "Employer ID", "forensics": "File evidence", "ml": "Pattern model",
        "extraction": "Reading the document", "verification": "Employer records", "bank": "Balances"}
REGISTRY = SAMPLES / "registry.json"

st.set_page_config(page_title="StubGuard - income document review", page_icon="🧾", layout="wide")
st.markdown(f"""
<link href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  html, body, [class*="css"], .stMarkdown, .stText, button, input, label, [data-baseweb="tab"] {{
    font-family: "Public Sans", "Segoe UI", system-ui, sans-serif !important; }}
  .block-container {{ padding-top: 2rem; max-width: 1320px; }}
  h1 {{ font-weight: 700; letter-spacing: -0.01em; color: {INK}; font-size: 1.75rem; margin-bottom: 0; }}
  h4 {{ font-size: 1rem !important; font-weight: 700 !important; color: {INK}; margin: 1.1rem 0 .2rem !important; }}
  .lede {{ color: #4A5868; margin: .25rem 0 1rem; max-width: 64ch; line-height: 1.5; }}
  .verdict {{ border-left: 6px solid var(--band); padding: .2rem 0 .2rem 1rem; margin-bottom: .75rem; }}
  .verdict h2 {{ font-size: 1.45rem; font-weight: 700; color: {INK}; margin: 0 0 .3rem; line-height: 1.25; }}
  .verdict .score {{ font-variant-numeric: tabular-nums; color: var(--band); font-weight: 600; }}
  .verdict p {{ margin: .35rem 0 0; color: #33414F; line-height: 1.5; max-width: 60ch; }}
  .tally {{ color: {MUTED}; font-size: .9rem; margin: 0 0 .25rem; }}
  .reasons {{ list-style: none; padding: 0; margin: 0 0 .5rem; }}
  .reasons li {{ display: grid; grid-template-columns: 1.75rem 1fr; gap: .6rem; padding: .7rem 0;
                 border-top: 1px solid {RULE}; line-height: 1.45; color: {INK}; }}
  .reasons.weak li {{ font-size: .92rem; color: #33414F; padding: .5rem 0; }}
  .reasons .n {{ width: 1.5rem; height: 1.5rem; border-radius: 50%; color: white; font-weight: 700;
                 font-size: .8rem; display: grid; place-items: center; margin-top: .1rem;
                 font-variant-numeric: tabular-nums; }}
  .reasons .kind {{ color: {MUTED}; font-size: .82rem; margin-top: .1rem; }}
  .crop {{ margin-top: .45rem; }}
  .crop img {{ max-width: 100%; width: auto; border: 1px solid {RULE}; border-radius: 4px; display: block;
               background: white; }}
  .crop .cap {{ color: {MUTED}; font-size: .78rem; margin: .3rem 0 .15rem; }}
  .fine {{ color: {MUTED}; font-size: .85rem; line-height: 1.5; max-width: 72ch; }}
  .empty {{ border: 1px dashed {RULE}; border-radius: 6px; padding: 2.2rem; color: #4A5868;
            text-align: center; background: white; margin-top: .5rem; }}
  .prose {{ max-width: 68ch; line-height: 1.6; color: #2B3846; }}
  [data-testid="stHeaderActionElements"] {{ display: none; }}
  .prose h3 {{ font-size: 1.1rem; font-weight: 700; color: {INK}; margin: 1.4rem 0 .3rem; }}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def run(data: bytes, suffix: str, use_ml: bool, use_llm: bool, registry: str = ""):
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
        fh.write(data)
        tmp = fh.name
    try:
        r = analyze_file(tmp, use_ml=use_ml, use_llm=use_llm, registry=registry or None)
        return r.to_dict(), r.flagged, r.metrics, r.stub
    finally:
        os.unlink(tmp)


@st.cache_data(show_spinner=False)
def page_image(data: bytes, suffix: str) -> tuple[Image.Image, float]:
    """Render the page; returns (image, points-to-pixels factor)."""
    if suffix == ".pdf":
        import pypdfium2 as pdfium
        scale = 2.0
        return pdfium.PdfDocument(data)[0].render(scale=scale).to_pil().convert("RGB"), scale
    return Image.open(io.BytesIO(data)).convert("RGB"), 1.0


def _font(size: int):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def draw_marks(img: Image.Image, factor: float, marks: list[dict]) -> Image.Image:
    """Draw numbered boxes; overlapping marks share one label."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    r = max(11, img.width // 75)
    font = _font(int(r * 1.1))

    def overlap(a, b) -> float:
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) or 1
        return ix * iy / small

    spots: list[dict] = []
    for m in marks:
        s = next((s for s in spots if overlap(s["box"], m["box"]) > 0.5), None)
        if s is None:
            s = {"box": list(m["box"]), "ns": set(), "status": m["status"]}
            spots.append(s)
        else:
            s["box"] = [min(s["box"][0], m["box"][0]), min(s["box"][1], m["box"][1]),
                        max(s["box"][2], m["box"][2]), max(s["box"][3], m["box"][3])]
            if m["status"] == "fail":
                s["status"] = "fail"
        s["ns"].add(m["n"])
    for s in spots:
        x0, t, x1, b = (v * factor for v in s["box"])
        col = MARK.get(s["status"], MARK["warn"])
        pad = factor + 2
        d.rectangle([x0 - pad, t - pad, x1 + pad, b + pad], outline=col, width=max(2, r // 5))
        label = ", ".join(str(n) for n in sorted(s["ns"]))
        w = max(2 * r, d.textlength(label, font=font) + r)
        cy, right = (t + b) / 2, x0 - pad - 4
        d.rounded_rectangle([right - w, cy - r, right, cy + r], radius=r, fill=col)
        d.text((right - w / 2, cy), label, fill="white", font=font, anchor="mm")
    return img


def row_crops(img: Image.Image, factor: float, boxes: list[list[float]], limit: int = 2) -> list[Image.Image]:
    """Row label plus a close-up of each flagged amount."""
    rows: list[list[float]] = []
    for b in sorted(boxes, key=lambda b: b[1]):
        if rows and abs(rows[-1][1] - b[1]) < 4:
            rows[-1] = [min(rows[-1][0], b[0]), min(rows[-1][1], b[1]),
                        max(rows[-1][2], b[2]), max(rows[-1][3], b[3])]
        else:
            rows.append(list(b))
    W, H = img.size
    out = []
    for x0, t, x1, b in rows[:limit]:
        X0, T, X1, B = x0 * factor, t * factor, x1 * factor, b * factor
        h = max(B - T, 8)
        top, bottom = int(max(0, T - 0.38 * h)), int(min(H, B + 0.38 * h))
        lab_l, lab_r = int(W * 0.04), int(W * 0.22)
        amt_l, amt_r = int(max(lab_r, X0 - 4.2 * h)), int(min(W, X1 + 2.2 * h))
        if amt_l <= lab_r + h:                      # amount sits near the label: one piece
            out.append(img.crop((lab_l, top, amt_r, bottom)))
            continue
        label, amount = img.crop((lab_l, top, lab_r, bottom)), img.crop((amt_l, top, amt_r, bottom))
        gap = int(h * 1.6)
        snip = Image.new("RGB", (label.width + gap + amount.width, bottom - top), "white")
        snip.paste(label, (0, 0))
        snip.paste(amount, (label.width + gap, 0))
        d = ImageDraw.Draw(snip)
        cy, r = (bottom - top) / 2, max(1.5, h / 12)
        for i in range(3):                          # dots = skipped part of the row
            cx = label.width + gap * (i + 1) / 4
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#9AA6B2")
        out.append(snip)
    return out


def b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def crop_html(img: Image.Image, caption: str = "") -> str:
    cap = f'<div class="cap">{html.escape(caption)}</div>' if caption else ""
    return f'<div class="crop">{cap}<img alt="{html.escape(caption or "Flagged line")}" src="data:image/png;base64,{b64(img)}"></div>'


def tally(report: dict) -> str:
    st_ = [c["status"] for c in report["all_checks"]]
    parts = [f"{st_.count('pass')} checks passed"]
    if st_.count("fail"):
        parts.append(f"{st_.count('fail')} failed")
    if st_.count("warn"):
        parts.append(f"{st_.count('warn')} raised a weak signal")
    if st_.count("skip"):
        parts.append(f"{st_.count('skip')} couldn't run for lack of data")
    return ", ".join(parts) + "."


def case_summary(name: str, report: dict, flagged) -> str:
    _, label, title, advice = BAND[report["risk_band"]]
    ex = report["extracted"]
    money = lambda d: f"${(d or {}).get('current') or 0:,.2f}"
    lines = [f"# StubGuard case summary: {name}", "",
             f"Analyzed: {datetime.now():%Y-%m-%d %H:%M}", "",
             f"**Result: {title}** (risk {report['risk_score']} of 100, band: {label})", "",
             f"Recommended next step: {advice}", "", "## Reasons", ""]
    lines += [f"{n}. [{'Strong' if f.status == 'fail' else 'Weak'}] {f.message}"
              for n, f in enumerate(flagged, start=1)] or ["No checks failed."]
    if "txns" in ex:
        lines += ["", "## Figures read from the document", "",
                  f"- Account holder: {ex['holder']}", f"- Period: {ex['period_start']} to {ex['period_end']}",
                  f"- Beginning balance: ${ex['opening'] or 0:,.2f}", f"- Ending balance: ${ex['closing'] or 0:,.2f}",
                  f"- Transactions: {len(ex['txns'])}", ""]
        return "\n".join(lines + ["_This summary supports a human review. It is not an eligibility decision._"])
    lines += ["", "## Figures read from the document", "",
              f"- Employee: {ex['employee']}", f"- Pay date: {ex['pay_date']}",
              f"- Pay period: {ex['period_start']} to {ex['period_end']} ({ex['pay_frequency']})",
              f"- Gross pay: {money(ex['gross'])}", f"- Net pay: {money(ex['net'])}",
              f"- Work state: {ex['work_state']}", "",
              "_This summary supports a human review. It is not an eligibility decision, and a low "
              "score does not prove a document is genuine._"]
    return "\n".join(lines)


def reviewer_decision(name: str, data: bytes, report: dict, metrics: dict, key: str) -> None:
    """Let the reviewer record the outcome; used when the model is retrained."""
    feats = metrics.get("features")
    if not feats:
        return
    st.markdown("#### Your decision")
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    choice = c1.segmented_control("After checking with the employer, this document is",
                                  ["Altered", "Genuine"], key=f"{key}-decision")
    if c2.button("Save decision", key=f"{key}-save", disabled=choice is None, width="stretch"):
        feedback.save(feats, 1 if choice == "Altered" else 0, hashlib.sha256(data).hexdigest(),
                      report["risk_score"])
        st.success("Saved. Only the check results are stored, not the document. "
                   "They're used the next time the model is retrained.")


def render_review(name: str, data: bytes, key: str, use_ml: bool, use_llm: bool, registry: str = "") -> None:
    suffix = Path(name).suffix.lower()
    with st.spinner("Checking the document..."):
        try:
            report, flagged, metrics, _ = run(data, suffix, use_ml, use_llm, registry)
        except Exception as exc:
            st.error(f"Couldn't read {name}: {exc}. Try a PDF exported from the payroll site, "
                     "or a sharp, well-lit photo.")
            return

    img, base = page_image(data, suffix)
    factor = base if metrics.get("coord_space") == "pdf_points" else 1.0
    marks = metrics.get("highlights", [])
    marked = draw_marks(img, factor, marks)

    rev_n, rev = next(((n, f) for n, f in enumerate(flagged, 1) if f.check_id == "forensics.revision_diff"),
                      (None, None))
    prev_raw = previous_revision_bytes(data) if rev is not None and suffix == ".pdf" else None
    prev_marked = None
    if prev_raw:
        p_img, p_base = page_image(prev_raw, ".pdf")
        orig = [{"n": rev_n, "box": c["box"], "status": "orig"} for c in rev.detail.get("changes", []) if c.get("box")]
        prev_marked = draw_marks(p_img, p_base, orig)

    left, right = st.columns([1.2, 1], gap="large")
    with left:
        view = "As uploaded"
        c1, c2 = st.columns([3, 2])
        with c1:
            if prev_marked is not None:
                view = st.segmented_control("Version", ["As uploaded", "As first saved"], default="As uploaded",
                                            key=f"{key}-view", label_visibility="collapsed") or "As uploaded"
        with c2:
            show = st.toggle("Show marks", value=True, key=f"{key}-marks")
        if view == "As first saved":
            st.image(prev_marked if show else page_image(prev_raw, ".pdf")[0], width="stretch",
                     caption="The file as it was first saved, recovered from inside the uploaded PDF. "
                             "Blue boxes show values that were changed afterwards.")
        else:
            st.image(marked if show else img, width="stretch",
                     caption=f"{name} - numbered marks match the reasons on the right")

    with right:
        col, _, title, advice = BAND[report["risk_band"]]
        st.markdown(f"""<div class="verdict" style="--band:{col}"><h2>{title}</h2>
          <span class="score">Risk {report['risk_score']} of 100</span><p>{advice}</p></div>
          <p class="tally">{tally(report)}</p>""", unsafe_allow_html=True)
        ver = metrics.get("verification")
        if registry and ver == "pass":
            st.markdown(f'<p class="tally" style="color:{BAND["low"][0]}">Gross and net pay match the employer\'s '
                        'payroll records.</p>', unsafe_allow_html=True)
        elif registry and ver == "skip" and metrics.get("doc_type") == "pay_stub":
            st.markdown('<p class="tally">This employer isn\'t covered by the payroll data source, so the '
                        'figures couldn\'t be confirmed at the source.</p>', unsafe_allow_html=True)

        boxes_for = lambda n: [m["box"] for m in marks if m["n"] == n]

        def item(n, f, crops: bool) -> str:
            c = MARK.get(f.status, MARK["warn"])
            extra = ""
            if crops and f is rev and prev_marked is not None and boxes_for(n):
                before = row_crops(prev_marked, base, boxes_for(n), limit=1)
                after = row_crops(marked, factor, boxes_for(n), limit=1)
                extra = crop_html(before[0], "First saved") + crop_html(after[0], "As uploaded")
            elif crops and boxes_for(n):
                extra = "".join(crop_html(im) for im in row_crops(marked, factor, boxes_for(n)))
            note = " - weak on its own" if f.status == "warn" else ""
            return (f'<li><span class="n" style="background:{c}">{n}</span><div>{html.escape(f.message)}'
                    f'<div class="kind">{KIND.get(f.category, f.category)}{note}</div>{extra}</div></li>')

        strong = [(n, f) for n, f in enumerate(flagged, 1) if f.status == "fail"]
        weak = [(n, f) for n, f in enumerate(flagged, 1) if f.status == "warn"]
        if strong:
            st.markdown("#### Strong evidence")
            st.markdown(f'<ul class="reasons">{"".join(item(n, f, True) for n, f in strong)}</ul>',
                        unsafe_allow_html=True)
        if weak:
            st.markdown("#### Weak signals")
            st.markdown('<p class="tally">Common in genuine documents too. They matter only alongside '
                        'strong evidence.</p>', unsafe_allow_html=True)
            st.markdown(f'<ul class="reasons weak">{"".join(item(n, f, False) for n, f in weak)}</ul>',
                        unsafe_allow_html=True)
        if not flagged:
            st.markdown("<p>All checks that could run passed.</p>", unsafe_allow_html=True)

        stem = Path(name).stem
        d1, d2 = st.columns(2)
        d1.download_button("Download case summary", case_summary(name, report, flagged),
                           file_name=f"{stem}-stubguard-summary.md", mime="text/markdown",
                           key=f"{key}-md", width="stretch")
        d2.download_button("Download full report", json.dumps(report, indent=2, default=str),
                           file_name=f"{stem}-stubguard-report.json", mime="application/json",
                           key=f"{key}-json", width="stretch")

        ex = report["extracted"]
        if metrics.get("doc_type") == "bank_statement":
            with st.expander("What was read from the statement"):
                st.table(pd.DataFrame([("Account holder", ex["holder"]),
                                       ("Statement period", f"{ex['period_start']} to {ex['period_end']}"),
                                       ("Beginning balance", f"{ex['opening'] or 0:,.2f}"),
                                       ("Total deposits", f"{ex['deposits'] or 0:,.2f}"),
                                       ("Total withdrawals", f"{ex['withdrawals'] or 0:,.2f}"),
                                       ("Ending balance", f"{ex['closing'] or 0:,.2f}")],
                                      columns=["Field", "Value"]).astype(str))
                st.dataframe(pd.DataFrame([(t["day"], t["desc"], t["withdrawal"], t["deposit"], t["balance"])
                                           for t in ex["txns"]],
                                          columns=["Date", "Description", "Withdrawal", "Deposit", "Balance"]),
                             hide_index=True, width="stretch")
        else:
            reviewer_decision(name, data, report, metrics, key)
            with st.expander("What was read from the document"):
                rows = [("Employee", ex["employee"]), ("Employee ID", ex.get("employee_id")),
                        ("Employer EIN", ex["ein"]), ("Work state", ex["work_state"]),
                        ("Pay frequency", ex["pay_frequency"]),
                        ("Pay period", f"{ex['period_start']} to {ex['period_end']}"), ("Pay date", ex["pay_date"])]
                for k in ("gross", "total_deductions", "net"):
                    v = ex.get(k) or {}
                    rows.append((k.replace("_", " ").capitalize(),
                                 f"{v.get('current') or 0:,.2f} this period, {v.get('ytd') or 0:,.2f} year to date"))
                for v in ex["deductions"].values():
                    rows.append((v["label"], f"{v.get('current') or 0:,.2f} this period"))
                st.table(pd.DataFrame(rows, columns=["Field", "Value"]).astype(str))
                st.caption(f"Read using: {ex['extraction_method']}. "
                           f"{int(metrics.get('coverage', 0) * 100)}% of checks had the data they needed.")
        with st.expander("Every check that ran"):
            st.table(pd.DataFrame([(c["check_id"], c["status"], c["message"]) for c in report["all_checks"]],
                                  columns=["Check", "Result", "Detail"]))


with st.sidebar:
    st.markdown("### Settings")
    use_ml = st.checkbox("Include the pattern model", value=True,
                         help="A classifier trained on known forgeries, blended with the rule checks.")
    use_reg = st.checkbox("Check employer payroll records", value=REGISTRY.exists(), disabled=not REGISTRY.exists(),
                          help="Compares pay stubs with a demo payroll data source that covers the sample employers.")
    registry = str(REGISTRY) if use_reg else ""
    use_llm = st.checkbox("Read fields with a vision model", value=False,
                          help="For layouts the built-in reader doesn't know. Needs ANTHROPIC_API_KEY.",
                          disabled=not os.environ.get("ANTHROPIC_API_KEY"))
    st.markdown('<p class="fine">Samples are synthetic: fictional employers and people. '
                'Uploaded files are analyzed in memory and not stored. Please don\'t upload real '
                'people\'s documents to a shared demo.</p>', unsafe_allow_html=True)

st.markdown("<h1>Income document review</h1>", unsafe_allow_html=True)
st.markdown('<p class="lede">Checks pay stubs and bank statements for altered numbers, impossible tax '
            'amounts and signs of editing, and shows where on the page each problem is.</p>', unsafe_allow_html=True)

samples = sorted(p.name for p in SAMPLES.glob("*") if p.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg")) \
    if SAMPLES.exists() else []
tab_review, tab_batch, tab_how = st.tabs(["Review a document", "Triage a batch", "How it works"])

with tab_review:
    a, b = st.columns([1, 1])
    up = a.file_uploader("Upload a pay stub or bank statement", type=["pdf", "png", "jpg", "jpeg"], key="one-up")
    pick = b.selectbox("Or open a sample", ["-"] + samples, index=0, key="one-pick",
                       help="Synthetic documents. Names say what was done to each one.")
    if up is not None:
        render_review(up.name, up.getvalue(), "one", use_ml, use_llm, registry)
    elif pick != "-":
        render_review(pick, (SAMPLES / pick).read_bytes(), "one", use_ml, use_llm, registry)
    else:
        st.markdown('<div class="empty">Upload a pay stub, or open a sample to see what a flagged '
                    'document looks like.</div>', unsafe_allow_html=True)

with tab_batch:
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    files = a.file_uploader("Upload an applicant's documents, or a whole stack", type=["pdf", "png", "jpg", "jpeg"],
                            accept_multiple_files=True, key="batch-up")
    if b.button("Use all samples", width="stretch"):
        st.session_state["batch-samples"] = True
    docs = [(f.name, f.getvalue()) for f in files or []]
    if not docs and st.session_state.get("batch-samples"):
        docs = [(n, (SAMPLES / n).read_bytes()) for n in samples]
    if not docs:
        st.markdown('<div class="empty">Upload documents to get a review queue, highest risk first. When '
                    'one person\'s pay stubs and bank statements are uploaded together, paychecks are matched '
                    'to deposits. Or use the samples.</div>', unsafe_allow_html=True)
    else:
        bar = st.progress(0.0, text="Checking documents...")
        rows, by_name, stubs, statements = [], {}, [], []
        short = lambda m: m if len(m) <= 110 else m[:107] + "..."
        for i, (name, data) in enumerate(docs):
            try:
                report, flagged, metrics, parsed = run(data, Path(name).suffix.lower(), use_ml, use_llm, registry)
                is_bank = metrics.get("doc_type") == "bank_statement"
                (statements if is_bank else stubs).append((name, parsed))
                main = flagged[0].message if flagged else "No problems found"
                rows.append({"Document": name, "Type": "Bank statement" if is_bank else "Pay stub",
                             "Risk": report["risk_score"], "Band": BAND[report["risk_band"]][1],
                             "Main reason": short(main)})
            except Exception as exc:
                rows.append({"Document": name, "Type": "-", "Risk": None, "Band": "Unreadable",
                             "Main reason": short(str(exc))})
            by_name[name] = data
            bar.progress((i + 1) / len(docs), text=f"Checked {i + 1} of {len(docs)}")
        bar.empty()
        cross = paychecks_vs_deposits(stubs, statements)
        for c in cross:                    # a missing paycheck makes the statement high risk
            if c["status"] == "fail":
                for r in rows:
                    if r["Document"] == c["statement"]:
                        r.update(Risk=max(r["Risk"] or 0, 90), Band="High", **{"Main reason": short(c["message"])})
        df = pd.DataFrame(rows).sort_values("Risk", ascending=False, na_position="first").reset_index(drop=True)
        counts = df["Band"].value_counts()
        need = int(counts.get("High", 0) + counts.get("Review", 0) + counts.get("Unreadable", 0))
        st.markdown(f'<p class="tally"><strong>{need} of {len(df)}</strong> documents need a closer look: '
                    f'{counts.get("High", 0)} high risk, {counts.get("Review", 0)} to review'
                    f'{", " + str(counts.get("Unreadable")) + " unreadable" if counts.get("Unreadable") else ""}. '
                    'Select a row to open it.</p>', unsafe_allow_html=True)
        tone = {"High": BAND["high"][0], "Review": BAND["review"][0], "Low": BAND["low"][0], "Unreadable": MUTED}
        styled = df.style.map(lambda v: f"color: {tone.get(v, INK)}; font-weight: 600", subset=["Band"])
        event = st.dataframe(styled, hide_index=True, width="stretch", on_select="rerun",
                             selection_mode="single-row", key="batch-table",
                             column_config={"Risk": st.column_config.ProgressColumn(
                                 "Risk", min_value=0, max_value=100, format="%d"),
                                 "Main reason": st.column_config.TextColumn(width="large")})
        st.download_button("Download queue as CSV", df.to_csv(index=False), file_name="stubguard-queue.csv",
                           mime="text/csv", key="batch-csv")
        if cross:
            st.markdown("#### Across documents")
            st.markdown('<p class="tally">Each paycheck on a pay stub should appear as a deposit on the same '
                        'person\'s bank statement. This catches statements that were edited and then '
                        're-balanced, which look consistent on their own.</p>', unsafe_allow_html=True)
            items = "".join(
                f'<li><span class="n" style="background:{MARK["fail"] if c["status"] == "fail" else BAND["low"][0]}">'
                f'{"!" if c["status"] == "fail" else "&#10003;"}</span><div>{html.escape(c["message"])}</div></li>'
                for c in cross)
            st.markdown(f'<ul class="reasons">{items}</ul>', unsafe_allow_html=True)
        if event.selection.rows:
            name = df.iloc[event.selection.rows[0]]["Document"]
            st.divider()
            render_review(name, by_name[name], "batch", use_ml, use_llm, registry)

with tab_how:
    st.markdown("""<div class="prose">
<h3>What it checks</h3>
<p><strong>The numbers.</strong> Payroll software never gets arithmetic or tax rates wrong. StubGuard
checks that earnings add up to gross pay, that gross minus deductions equals net pay, that Social Security
is 6.2% and Medicare 1.45% of wages, that workers in states without income tax have none withheld, and that
year-to-date totals match how many paydays have passed.</p>
<p><strong>The file.</strong> Edits leave traces. It looks for numbers typed over hidden numbers, white
boxes covering text, amounts in a different font or slightly out of line, and, where a PDF editor saved
changes on top of the original, it recovers the earlier version and shows what changed.</p>
<p><strong>The pattern.</strong> A model trained on synthetic genuine and forged stubs weighs all of these
clues together, including weak ones that mean little on their own. Reviewers can record their final
decision on each document, and those decisions are used when the model is retrained.</p>
<p><strong>The source.</strong> Where the employer's payroll data is available, the pay stub's gross and net
pay are compared with what the employer actually paid. This catches fakes whose math is perfect.</p>
<p><strong>Bank statements.</strong> Every running balance and total must reconcile. When one person's pay
stubs and statements are checked together, each paycheck must appear as a deposit.</p>
<h3>What the result means</h3>
<p><strong>Low</strong>: nothing suggests tampering. <strong>Review</strong>: something didn't add up;
ask for another document or confirm with the employer. <strong>High</strong>: strong evidence of
alteration; confirm income directly with the employer.</p>
<h3>What it can't do</h3>
<p>A carefully made fake with correct math can pass every check, so a low score is not proof that a
document is genuine. People also re-save, merge and photograph documents for innocent reasons, which is
why those signals are treated as weak. The result is a reason to look closer, never a decision about
anyone's eligibility.</p>
</div>""", unsafe_allow_html=True)

st.markdown('<p class="fine" style="margin-top:2rem">StubGuard supports human review. It is not an '
            'eligibility decision.</p>', unsafe_allow_html=True)