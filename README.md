# StubGuard

**Explainable detection of altered and AI-generated pay stubs for benefits programs.**

![Reviewer app flagging a forged pay stub](docs/screenshot.png)

## The problem

Y Combinator's Winter 2027 Request for Startups, *Plaid for Government Benefits*, describes how benefit
applicants prove their income: by uploading pay stubs that caseworkers check by hand. YC notes that the
GAO estimates federal fraud losses at up to half a trillion dollars a year, that AI can now forge a pay
stub in seconds, and that starting in 2027 states must re-verify millions of Medicaid enrollees every six
months. ([ycombinator.com/rfs](https://www.ycombinator.com/rfs))

StubGuard is the document-side half of that problem: given an uploaded pay stub, it decides how much to
trust the document, explains why in plain language, and shows where on the page each problem is.

## How it works

Four independent layers, so a forger has to defeat all of them:

| Layer | What it checks | Why it's hard to fool |
|---|---|---|
| **Extraction** | PDF text layer (with fonts and positions), Tesseract OCR for scans, optional vision LLM for unfamiliar layouts | The LLM prompt forbids "fixing" numbers, which would erase the evidence |
| **Rules (15 checks)** | Arithmetic; Social Security = 6.2% and Medicare = 1.45% of wages; their 4.28 ratio; no state tax in no-tax states; YTD consistent with pay periods elapsed; annual Social Security cap; pay-date logic; EIN prefix | Payroll software never gets these wrong; forgers often do |
| **Forensics** | Recovers the **previous saved version** inside an edited PDF and diffs the amounts; text drawn over hidden text; white boxes over retyped values; off-font, off-size or misaligned amounts; editor metadata | Evidence of *how* the file was made, independent of what it says |
| **ML** | Gradient-boosted classifier over all signals, blended 50/50 with the rule score | Learns combinations of weak signals |

Output: a 0-100 risk score, a band (`low` / `review` / `high`), plain-language reasons ordered by strength,
and page coordinates for every reason.

## Quick start

```bash
pip install -r requirements.txt          # plus Tesseract for scans (see requirements.txt)

streamlit run app.py                     # reviewer app with samples built in

python -m stubguard.analyze samples/*.pdf            # command line
python -m stubguard.analyze stub.pdf --json          # full machine-readable report
python -m stubguard.analyze stub.pdf --llm           # vision-LLM extraction (needs ANTHROPIC_API_KEY)

pytest                                   # 40 tests
```

Rebuild the dataset, model and evaluation from scratch (about 2 minutes):

```bash
python -m synth.generate --out data/synth --genuine 600 --per-forgery 120 --seed 7 --max-date 2026-12-16
python scripts/build_features.py
python scripts/train.py
python scripts/evaluate.py               # writes reports/evaluation.md
python scripts/make_samples.py           # regenerates samples/
```

## The synthetic dataset

Real forged pay stubs aren't publicly available, so StubGuard ships a generator. It simulates a full year
of payroll for fictional employees, so every genuine stub is internally consistent down to the YTD
totals, and renders them in three different layouts. It then forges them the way people actually do:

| Forgery type | What the forger did |
|---|---|
| `overlay_net` | Covered net pay with a white box and typed a bigger number |
| `overlay_consistent` | Inflated earnings, gross and net together so the net-pay equation still balances |
| `clean_edit` | Edited the text itself in a PDF editor; half were then "printed to PDF" to erase the edit history |
| `regen_naive` | Generated a whole stub with an AI/template tool: plausible-looking but inconsistent numbers |
| `regen_careful` | Regenerated with *correct* payroll math at an inflated salary, sometimes leaving small tells |

Genuine documents include **harmless re-saves and browser prints**, so the model can't learn that "edited
file = fraud." Every file carries metadata marking it as a synthetic research sample.

## Results

1,200 synthetic documents. Full report: [reports/evaluation.md](reports/evaluation.md).

| Scorer | ROC AUC | Precision | Recall | False-positive rate |
|---|---|---|---|---|
| Rules + forensics | 0.957 | 0.994 | 0.872 | 0.6% |
| ML only | 0.990 | 0.961 | 0.950 | 3.9% |
| **Blended** | **0.986** | **0.983** | **0.944** | **1.7%** |

**Leave-one-forgery-type-out** (the model never sees that forgery family during training):

| Held-out type | Rules + forensics | ML only | Blended |
|---|---|---|---|
| clean_edit | 100% | 64% | 100% |
| overlay_consistent | 100% | 100% | 100% |
| overlay_net | 100% | 100% | 100% |
| regen_naive | 98% | 93% | 98% |
| regen_careful | 43% | 33% | 49% |

The ML model alone generalizes poorly to an unseen edit technique (64%), while the deterministic layers
catch it every time. That's the case for the hybrid design.

## What I learned

1. **Shortcut learning.** The first model's most important feature was "the PDF says payroll software
   made it." Forgers can set that string in seconds. I added spoofed metadata to the forgeries; the
   model shifted to tax-rate and date checks.
2. **Real life breaks naive rules.** A one-time bonus inflates YTD gross, which made the YTD rule flag
   genuine stubs. The fix was to measure YTD on the recurring salary/wage line.
3. **Some popular techniques are weak.** Error level analysis on images caught 2 of 15 edited scans and
   false-alarmed on 1 of 15 genuine ones. It's kept as a low-weight warning, not a verdict.
4. **Document checks have a ceiling.** A careful forger who gets the payroll math right is close to
   undetectable from the document alone. That ceiling is exactly why YC's thesis is about verifying
   income *at the source*.

## Responsible use

- The score is for **triage**: deciding which documents a human should look at more closely. It must
  never automatically deny anyone benefits.
- A low score is not proof a document is genuine.
- Applicants re-save, merge and photograph documents for innocent reasons. Metadata signals are
  deliberately weak and never produce a high score on their own.
- Pay stubs contain sensitive personal data. For government deployment, run extraction on-premises
  (swap `llm_extract.py` for a local vision model; the interface stays the same).
- Validate on real documents, including false-positive rates across employers and document sources,
  before any real-world use.

## Project layout

```
stubguard/          the detector
  extract.py        text layer / OCR -> words -> structured PayStub
  llm_extract.py    optional vision-LLM extractor (same output)
  rules.py          15 explainable consistency checks
  forensics.py      PDF structure, revision diff, text-layer and image forensics
  features.py       feature vector for the classifier
  analyze.py        scoring, banding, highlights, CLI
  constants.py      tax rates, wage bases, state lists (update yearly)
synth/              synthetic data generator
  payroll.py        year-long payroll simulation
  render.py         three pay stub layouts
  forge.py          forgery simulator + genuine variants
  generate.py       dataset CLI
scripts/            build_features, train, evaluate, make_samples
app.py              Streamlit reviewer app
tests/              rule unit tests + end-to-end pipeline tests
samples/            named demo documents (PDFs and scans)
models/             trained classifier
reports/            evaluation report
```

## Roadmap

- **Validate on real data.** Collect consented, redacted genuine stubs; test the image path on public
  document-tampering datasets such as DocTamper.
- **More layouts.** Use the vision-LLM extractor to cover any layout, and grow the template set in the
  generator.
- **More documents.** Bank statements, W-2s and benefit award letters share the same approach.
- **Verify at the source.** Cross-check extracted employer and income against payroll or tax data with
  the applicant's consent. That closes the gap that `regen_careful` exposes.
- **Stronger image forensics.** A trained manipulation detector instead of ELA.

## Notes

Withholding in the synthetic generator uses simplified federal brackets and approximate state rates.
They're realistic enough for plausibility checks, but they are not real withholding tables. Social
Security and Medicare follow the statute, with wage bases for 2024-2027 in `stubguard/constants.py`.
