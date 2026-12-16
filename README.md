# StubGuard

[![tests](https://github.com/RonitJariwala/StubGuard/actions/workflows/tests.yml/badge.svg)](https://github.com/RonitJariwala/StubGuard/actions/workflows/tests.yml)

**Explainable detection of altered and AI-generated income documents (pay stubs and bank statements) for
government benefits programs.**

![Reviewer app flagging a forged pay stub](docs/screenshot.png)

## The problem

Y Combinator's Winter 2027 Request for Startups, *Plaid for Government Benefits*, describes how benefit
applicants prove their income: by uploading documents that caseworkers check by hand. YC notes that the
GAO estimates federal fraud losses at up to half a trillion dollars a year, that AI can now forge a pay
stub in seconds, and that starting in 2027 states must re-verify millions of Medicaid enrollees every six
months. ([ycombinator.com/rfs](https://www.ycombinator.com/rfs))

StubGuard decides how much to trust an income document, explains why in plain language, and shows where
on the page each problem is. For benefits, the usual fraud is *lowering* income to qualify, so the system
is trained and tested on both lowered and raised income.

## How it works

| Layer | What it checks |
|---|---|
| **Extraction** | PDF text layer with fonts and positions; Tesseract OCR for photos and scans; optional vision LLM for unfamiliar layouts, prompted to transcribe rather than "fix" numbers |
| **Rules** | Pay stubs: arithmetic, Social Security 6.2% and Medicare 1.45%, no state tax in no-tax states, YTD vs. paydays elapsed, the annual Social Security cap, pay dates, EIN prefixes. Bank statements: every running balance, totals, ending balance, dates |
| **Forensics** | Recovers the **previous saved version** inside an edited PDF and diffs the amounts; text drawn over hidden text; white boxes over retyped values; off-font, off-size or misaligned amounts; editor metadata (weak) |
| **ML** | Gradient-boosted classifier over all pay stub signals, blended 50/50 with the rule score |
| **Employer records** | Compares gross and net pay with the employer's payroll records (a simulated payroll data source) |
| **Across documents** | Every paycheck on a pay stub must appear as a deposit on the same person's bank statement |

## Reviewer app

- **Plain-language verdict** with a next step. It never says "deny"; the strongest recommendation is to
  confirm income with the employer.
- **Strong evidence vs. weak signals**, with a close-up of the exact line for every reason.
- **Before and after:** when an edited PDF still contains its original version, both are shown.
- **Batch triage:** upload a stack of documents, get a queue sorted by risk, plus cross-document checks.
- **Reviewer decisions:** after checking with the employer, the reviewer records "Altered" or "Genuine".
  Only the check results are stored, never the document, and retraining uses them.
- **Downloads:** a case summary for the file and the full JSON report.

![Batch triage with cross-document checks](docs/screenshot-batch.png)

## Quick start

```bash
pip install -r requirements.txt          # plus Tesseract for photos/scans (see requirements.txt)
streamlit run app.py                     # reviewer app with samples built in

python -m stubguard.analyze samples/*.pdf                                # command line
python -m stubguard.analyze stub.pdf --registry samples/registry.json    # with employer records
python -m stubguard.analyze stub.pdf --json                              # full report
pytest                                                                   # 63 tests
```

Rebuild the dataset, model and reports from scratch (about 3 minutes):

```bash
python -m synth.generate --out data/synth --genuine 600 --per-forgery 120 --seed 7 --max-date 2026-12-16
python scripts/build_features.py
python scripts/train.py                  # also uses reviewer decisions in feedback/, if any
python scripts/evaluate.py               # reports/evaluation.md
python scripts/evaluate_bank.py          # reports/bank_evaluation.md
python scripts/red_team.py               # adversarial attacks, see docs/RED_TEAM.md
python scripts/make_samples.py           # samples/ and samples/registry.json
```

## The synthetic dataset

Real forged documents aren't publicly available, so StubGuard ships a generator. It simulates a year of
payroll for fictional employees (every genuine stub is consistent down to the YTD totals), renders three
pay stub layouts, and forges them the way people actually do:

| Forgery type | What the forger did |
|---|---|
| `overlay_net` | Covered net pay with a white box and typed a different number |
| `overlay_consistent` | Changed earnings, gross and net together so the net-pay equation still balances |
| `clean_edit` | Edited the text in a PDF editor; half were then "printed to PDF" to erase the edit history |
| `regen_naive` | A whole stub from an AI/template tool, with plausible but inconsistent numbers |
| `regen_careful` | Regenerated with correct payroll math at a fake salary |

Each forgery lowers income (55%) or raises it (45%). Genuine documents include re-saves, browser prints
and **stripped metadata**, so the model can't learn shortcuts. Bank statements have their own generator
with lowered and deleted paycheck deposits. Every file is marked as a synthetic research sample.

## Results

Pay stubs, 1,200 documents, 30% held out. Full report: [reports/evaluation.md](reports/evaluation.md).

| Scorer | ROC AUC | Precision | Recall | False-positive rate |
|---|---|---|---|---|
| Rules + forensics | 0.955 | 1.000 | 0.861 | 0.0% |
| ML only | 0.983 | 0.960 | 0.922 | 3.9% |
| **Blended** | **0.982** | **1.000** | **0.917** | **0.0%** |
| **Blended + employer records** | | | **0.978** | **0.0%** |

- Lowered income caught 96%, raised income 84%.
- Edit-based forgeries are caught 100% of the time even when that forgery type is **held out of
  training**. The ML model alone manages 78-100% on unseen types, which is the case for the hybrid design.
- Careful regenerations: 64% from the document alone, **94% with employer records**.

Bank statements ([reports/bank_evaluation.md](reports/bank_evaluation.md)): 0% false positives, 100% of
retyped deposits and 100% of edits that kept their history caught. Statements that were re-balanced and
flattened are consistent on their own; the cross-document check catches them when pay stubs are provided.

## Red team

I attacked the detector as an informed forger would ([docs/RED_TEAM.md](docs/RED_TEAM.md)). It found a
real bug: the model had learned "no metadata = fake," so **47% of genuine stubs with stripped metadata
were flagged**. After adding such documents to training, that dropped to 0%. It also showed that perfect
math is only caught at the source (0-4% from the document alone, 100% with employer records).

## What I learned

1. **Shortcut learning, twice.** First the model trusted the PDF's "Producer" field, then it treated
   missing metadata as proof of fraud. Both were caught by asking why a result looked too good.
2. **Real life breaks naive rules.** A one-time bonus made genuine YTD totals look wrong until the rule
   used the regular salary line.
3. **Fraud direction matters.** Benefits fraud lowers income; early versions only trained on raised
   income. Lowering makes YTD totals impossible, which the rules catch; raising looks like a mid-year
   hire, which they can't.
4. **Document checks have a ceiling.** Verifying at the source and across documents closes the gap.

## Responsible use

- The score is for **triage**. It must never automatically deny anyone benefits, and a low score is not
  proof a document is genuine.
- Metadata and re-save signals are deliberately weak; people handle documents in innocent ways.
- Reviewer decisions store check results only, never documents or personal details.
- For government deployment, run extraction on-premises (swap `llm_extract.py` for a local model).
- Validate on real, consented documents before any real-world use.

## Run the demo online

The repo is ready for [Streamlit Community Cloud](https://streamlit.io/cloud) (free):

1. Sign in with GitHub and click **Create app**.
2. Pick this repo, branch `main`, main file `app.py`. Under advanced settings choose Python 3.12.
3. Click **Deploy**. `requirements.txt` installs the Python packages and `packages.txt` installs Tesseract.

## Project layout

```
stubguard/          the detector
  extract.py        text layer / OCR -> structured PayStub
  llm_extract.py    optional vision-LLM extractor
  rules.py          pay stub consistency checks
  bank.py           bank statement parsing and checks
  forensics.py      PDF structure, revision diff, text-layer and image forensics
  verify.py         employer payroll records
  crosscheck.py     paychecks vs. bank deposits
  feedback.py       reviewer decisions for retraining
  features.py       feature vector for the classifier
  analyze.py        scoring, banding, highlights, CLI
  constants.py      tax rates, wage bases, state lists (update yearly)
synth/              synthetic data: payroll.py, render.py, forge.py, bank.py, generate.py
scripts/            build_features, train, evaluate, evaluate_bank, red_team, make_samples
app.py              Streamlit reviewer app
tests/              63 tests
samples/            demo documents and a demo payroll registry
models/             trained classifier
reports/, docs/     evaluation reports, red-team write-up, screenshots
.github/workflows/  CI: runs the tests on every push
```

## Roadmap

- Validate on real, consented documents; test the image path on public tampering datasets such as DocTamper.
- Ask for two consecutive pay stubs: their YTD totals must agree, which closes the "raised pay" gap.
- Cover more layouts via the vision extractor, and more documents (W-2s, benefit letters).
- Replace error level analysis with a trained image-manipulation detector.

## Notes

Withholding in the generator uses simplified federal brackets and approximate state rates, good for
plausibility checks but not real withholding tables. Social Security and Medicare follow the statute, with
wage bases for 2024-2027 in `stubguard/constants.py`.