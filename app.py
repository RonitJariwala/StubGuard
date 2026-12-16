"""StubGuard reviewer app.      streamlit run app.py

A caseworker uploads a pay stub and sees: a plain-language verdict, the reasons,
and numbered marks on the document showing where each problem is.
"""
from __future__ import annotations

import hashlib
import html
import os
import tempfile
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw, ImageFont

from stubguard.analyze import analyze_file

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
INK, PAPER, RULE = "#1C2733", "#F6F7F9", "#D5DCE4"
BAND = {
    "low": ("#2F7A57", "No signs of tampering found",
            "The numbers are consistent and nothing suggests the file was altered. Process normally."),
    "review": ("#A86B12", "Some checks did not pass",
               "Ask for another recent pay stub or confirm income with the employer before deciding."),
    "high": ("#B0302A", "Strong signs this document was altered",
             "Confirm income directly with the employer. Do not rely on this document alone."),
}
MARK = {"fail": "#B0302A", "warn": "#A86B12"}

st.set_page_config(page_title="StubGuard - pay stub review", page_icon="🧾", layout="wide")
st.markdown(f"""
<link href="https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  html, body, [class*="css"], .stMarkdown, .stText, button, input, label {{
    font-family: "Public Sans", "Segoe UI", system-ui, sans-serif !important; }}
  .block-container {{ padding-top: 2rem; max-width: 1280px; }}
  h1 {{ font-weight: 700; letter-spacing: -0.01em; color: {INK}; font-size: 1.75rem; margin-bottom: 0; }}
  .lede {{ color: #4A5868; margin: .25rem 0 1.5rem; max-width: 62ch; line-height: 1.5; }}
  .verdict {{ border-left: 6px solid var(--band); padding: .25rem 0 .25rem 1rem; margin-bottom: 1.25rem; }}
  .verdict h2 {{ font-size: 1.45rem; font-weight: 700; color: {INK}; margin: 0 0 .35rem; line-height: 1.25; }}
  .verdict .score {{ font-variant-numeric: tabular-nums; color: var(--band); font-weight: 600; }}
  .verdict p {{ margin: .35rem 0 0; color: #33414F; line-height: 1.5; max-width: 60ch; }}
  .reasons {{ list-style: none; padding: 0; margin: 0 0 1rem; }}
  .reasons li {{ display: grid; grid-template-columns: 1.75rem 1fr; gap: .6rem; padding: .7rem 0;
                 border-top: 1px solid {RULE}; line-height: 1.45; color: {INK}; }}
  .reasons .n {{ width: 1.5rem; height: 1.5rem; border-radius: 50%; color: white; font-weight: 700;
                 font-size: .8rem; display: grid; place-items: center; margin-top: .1rem;
                 font-variant-numeric: tabular-nums; }}
  .reasons .kind {{ color: #5B6876; font-size: .85rem; }}
  .fine {{ color: #5B6876; font-size: .85rem; line-height: 1.5; max-width: 70ch; }}
  .empty {{ border: 1px dashed {RULE}; border-radius: 6px; padding: 2.5rem; color: #4A5868;
            text-align: center; background: white; }}
</style>
""", unsafe_allow_html=True)

KIND = {"math": "Arithmetic", "statutory": "Tax rules", "ytd": "Year-to-date totals", "dates": "Dates",
        "identity": "Employer ID", "forensics": "File evidence", "ml": "Pattern model",
        "extraction": "Reading the document"}


@st.cache_data(show_spinner=False)
def run(data: bytes, suffix: str, use_ml: bool, use_llm: bool):
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
        fh.write(data)
        tmp = fh.name
    try:
        r = analyze_file(tmp, use_ml=use_ml, use_llm=use_llm)
        return r.to_dict(), r.flagged, r.metrics
    finally:
        os.unlink(tmp)


@st.cache_data(show_spinner=False)
def page_image(data: bytes, suffix: str) -> tuple[Image.Image, float]:
    """Page as an image plus the factor from analysis coordinates to pixels."""
    if suffix == ".pdf":
        import pypdfium2 as pdfium
        scale = 2.0
        return pdfium.PdfDocument(data)[0].render(scale=scale).to_pil().convert("RGB"), scale
    import io
    return Image.open(io.BytesIO(data)).convert("RGB"), 1.0


def draw_marks(img: Image.Image, factor: float, marks: list[dict]) -> Image.Image:
    """One outlined box per location; reasons that share a location share a label."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    r = max(11, img.width // 75)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", int(r * 1.1))
    except OSError:
        font = ImageFont.load_default()
    def overlap(a, b) -> float:
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) or 1
        return ix * iy / small

    spots: list[dict] = []
    for m in marks:
        s = next((s for s in spots if overlap(s["box"], m["box"]) > 0.5), None)
        if s is None:
            s = {"box": list(m["box"]), "ns": set(), "fail": False}
            spots.append(s)
        else:                                   # grow to the union of both boxes
            s["box"] = [min(s["box"][0], m["box"][0]), min(s["box"][1], m["box"][1]),
                        max(s["box"][2], m["box"][2]), max(s["box"][3], m["box"][3])]
        s["ns"].add(m["n"])
        s["fail"] |= m["status"] == "fail"
    for s in spots:
        x0, t, x1, b = (v * factor for v in s["box"])
        col = MARK["fail" if s["fail"] else "warn"]
        pad = factor + 2
        d.rectangle([x0 - pad, t - pad, x1 + pad, b + pad], outline=col, width=max(2, r // 5))
        label = ", ".join(str(n) for n in sorted(s["ns"]))
        tw = d.textlength(label, font=font)
        w = max(2 * r, tw + r)
        cy = (t + b) / 2
        right = x0 - pad - 4
        d.rounded_rectangle([right - w, cy - r, right, cy + r], radius=r, fill=col)
        d.text((right - w / 2, cy), label, fill="white", font=font, anchor="mm")
    return img


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### Check a pay stub")
    up = st.file_uploader("Upload a PDF or photo", type=["pdf", "png", "jpg", "jpeg"])
    samples = sorted(p.name for p in SAMPLES.glob("*")) if SAMPLES.exists() else []
    pick = st.selectbox("Or open a sample", ["-"] + samples, index=0,
                        help="Synthetic documents. Names say what was done to each one.")
    st.markdown("---")
    use_ml = st.checkbox("Include the pattern model", value=True,
                         help="A classifier trained on known forgeries, blended with the rule checks.")
    use_llm = st.checkbox("Read fields with a vision model", value=False,
                          help="For layouts the built-in reader doesn't know. Needs ANTHROPIC_API_KEY.",
                          disabled=not os.environ.get("ANTHROPIC_API_KEY"))
    st.markdown('<p class="fine">Every document here is synthetic. Fictional employers and people.</p>',
                unsafe_allow_html=True)

st.markdown("<h1>Pay stub review</h1>", unsafe_allow_html=True)
st.markdown('<p class="lede">Checks an income document for altered numbers, impossible tax '
            'amounts and signs of editing, and shows where on the page each problem is.</p>',
            unsafe_allow_html=True)

if up is not None:
    data, name = up.getvalue(), up.name
elif pick != "-":
    data, name = (SAMPLES / pick).read_bytes(), pick
else:
    st.markdown('<div class="empty">Upload a pay stub in the sidebar, or open one of the samples '
                'to see what a flagged document looks like.</div>', unsafe_allow_html=True)
    st.stop()

suffix = Path(name).suffix.lower()
with st.spinner("Checking the document..."):
    try:
        report, flagged, metrics = run(data, suffix, use_ml, use_llm)
    except Exception as exc:
        st.error(f"Couldn't read this file: {exc}. Try a PDF exported from the payroll site, "
                 "or a sharp, well-lit photo.")
        st.stop()

left, right = st.columns([1.25, 1], gap="large")
with left:
    img, base = page_image(data, suffix)
    factor = base if metrics.get("coord_space") == "pdf_points" else 1.0
    st.image(draw_marks(img, factor, metrics.get("highlights", [])), width="stretch",
             caption=f"{name} - numbered marks match the reasons on the right")

with right:
    col, title, advice = BAND[report["risk_band"]]
    st.markdown(f"""<div class="verdict" style="--band:{col}">
      <h2>{title}</h2>
      <span class="score">Risk {report['risk_score']} of 100</span>
      <p>{advice}</p></div>""", unsafe_allow_html=True)

    if flagged:
        items = []
        for n, f in enumerate(flagged, start=1):
            c = MARK.get(f.status, MARK["warn"])
            items.append(f'<li><span class="n" style="background:{c}">{n}</span><div>'
                         f'{html.escape(f.message)}<div class="kind">{KIND.get(f.category, f.category)}'
                         f'{" - weak signal on its own" if f.status == "warn" else ""}</div></div></li>')
        st.markdown(f'<ul class="reasons">{"".join(items)}</ul>', unsafe_allow_html=True)
    else:
        st.markdown('<p>All checks that could run passed.</p>', unsafe_allow_html=True)

    ex = report["extracted"]
    with st.expander("What was read from the document"):
        rows = [("Employee", ex["employee"]), ("Employer EIN", ex["ein"]), ("Work state", ex["work_state"]),
                ("Pay frequency", ex["pay_frequency"]), ("Pay period", f"{ex['period_start']} to {ex['period_end']}"),
                ("Pay date", ex["pay_date"])]
        for k in ("gross", "total_deductions", "net"):
            v = ex.get(k) or {}
            rows.append((k.replace("_", " ").capitalize(),
                         f"{v.get('current') or 0:,.2f} this period, {v.get('ytd') or 0:,.2f} year to date"))
        for key, v in ex["deductions"].items():
            rows.append((v["label"], f"{v.get('current') or 0:,.2f} this period"))
        st.table({"Field": [r[0] for r in rows], "Value": [str(r[1]) for r in rows]})
        st.caption(f"Read using: {ex['extraction_method']}. "
                   f"{int(metrics.get('coverage', 0) * 100)}% of checks had the data they needed.")

    with st.expander("Every check that ran"):
        allc = report["all_checks"]
        st.table({"Check": [c["check_id"] for c in allc], "Result": [c["status"] for c in allc],
                  "Detail": [c["message"] for c in allc]})

st.markdown('<p class="fine">This score helps decide which documents need a closer look. It is not a '
            'decision about eligibility, and a low score does not prove a document is genuine: a '
            'carefully made fake can pass every check. Confirm income at the source when stakes are high.</p>',
            unsafe_allow_html=True)
