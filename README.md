# StubGuard

[![tests](https://github.com/RonitJariwala/StubGuard/actions/workflows/tests.yml/badge.svg)](https://github.com/RonitJariwala/StubGuard/actions/workflows/tests.yml)

**Explainable detection of altered and AI-generated income documents (pay stubs and bank statements) for
government benefits programs.**

![Reviewer app flagging a forged pay stub](docs/screenshot.png)

<details>
<summary>Dark theme</summary>

![The same review in the dark theme](docs/screenshot-dark.png)

</details>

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
| **Extraction** | PDF text layer with fonts and positions, read by column headers ("Current", "This Period", "YTD") rather than fixed positions; Tesseract OCR for photos and scans; optional vision LLM, prompted to transcribe rather than "fix" numbers |
| **Rules** | Pay stubs: arithmetic, Social Security 6.2% and Medicare 1.45%, no state tax in no-tax states, YTD vs. paydays elapsed, the annual Social Security cap, pay dates, EIN prefixes. Bank statements: every running balance, totals, ending balance, dates |
| **Forensics** | Recovers the **previous saved version** inside an edited PDF and diffs the amounts; text drawn over hidden text; white boxes over retyped values; off-font, off-size or misaligned amounts; editor metadata (weak) |
| **ML** | Gradient-boosted classifier over all pay stub signals, blended 50/50 with the rule score |
| **Employer records** | Compares gross and net pay with the employer's payroll records (a simulated payroll data source) |
| **Across documents** | Consecutive pay stubs must agree (last YTD + this pay = this YTD); two stubs for the same paycheck must match; every paycheck must appear as a deposit on the same person's bank statement |

## The website

A React and TypeScript frontend talking to a FastAPI backend, built for the person who actually decides: a benefits
caseworker.

- **Evidence on the page.** Every reason is numbered and marked on the document. Hover a reason to
  highlight its spot, click a mark to jump to its explanation, and zoom in.
- **Compare versions.** When an edited PDF still contains its original version, drag a slider across the
  page to wipe between "first saved" and "as uploaded."
- **Plain-language verdict** with a next step and a risk meter. It never says "deny"; the strongest
  recommendation is to confirm income with the employer.
- **Batch triage.** Drop a stack of documents and watch the queue fill in live, sorted by risk, with
  filters, search, CSV export, and a slide-over panel for each document. One person's pay stubs and bank
  statements are matched paycheck to deposit.
- **Reviewer decisions.** After checking with the employer, the reviewer marks a document altered or
  genuine. Only the check results are stored, never the document, and retraining uses them.
- **Downloads:** a case summary for the file and the full JSON report.
- **Light and dark themes.** A React `ThemeProvider` (`frontend/src/theme/ThemeContext.jsx`) exposes
  `useTheme()` to every component. It follows the system setting until you pick one, remembers the
  choice, and switches with a circular reveal from the toggle. Documents stay white in both, like paper.
- **Motion with a purpose.** When a check finishes, the evidence marks draw themselves onto the page in
  reason order while the verdict slides in and the risk score counts up. Tabs, lists, drawers and
  notifications animate in and out. Everything respects the system's reduced-motion setting.
- **Keyboard shortcuts.** Step through reasons with J and K, toggle marks with M, compare with C, zoom
  with + and -, move through the batch queue with J, K, Enter and the arrow keys. Press ? for the list.
- **Drop files anywhere** on the page, jump back to recently checked documents, and get notified when
  a batch finishes.
- **Search everything** with Ctrl+K (or ⌘K): pages, every sample, and actions like checking all samples.
- **Explanations where you need them.** Each reason has a "Why this matters" note, and the How it works
  page covers every check, how the score is calculated, measured accuracy, limits and a glossary.
- **Typography:** Source Serif 4 for headings and Public Sans for the interface, bundled with the site so
  nothing loads from a third party.
- **Works on phones.** A menu replaces the navigation, a Document / Findings switch replaces the
  side-by-side layout (tapping a mark jumps to its explanation), and the batch queue becomes cards.

![Comparing the first saved version with the uploaded one](docs/screenshot-compare.png)

![Batch triage with cross-document checks](docs/screenshot-batch.png)

## Quick start

```bash
pip install -r requirements.txt          # plus Tesseract for photos/scans (see requirements.txt)
python app.py                            # then open http://localhost:8000

python -m stubguard.analyze samples/*.pdf                                # command line
python -m stubguard.analyze stub.pdf --registry samples/registry.json    # with employer records
python -m stubguard.analyze stub.pdf --json                              # full report
pytest                                                                   # 130 tests
```

The built website is committed in `frontend/dist`, so Node isn't needed to run it. To change the UI:

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, with the Python server running on port 8000
npm run build        # writes frontend/dist, which app.py serves
```

### API

| Endpoint | What it does |
|---|---|
| `POST /api/analyze` | Check an uploaded file (`file`) or a sample (`sample`); returns the verdict, reasons with page coordinates, extracted fields and page images |
| `POST /api/crosscheck` | Match paychecks to bank deposits across documents already checked |
| `POST /api/feedback` | Record a reviewer decision for retraining |
| `GET /api/samples`, `GET /api/info` | Sample list; whether the model, employer records and OCR are available |

Interactive API docs are at http://localhost:8000/docs.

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

## Reading layouts it has never seen

The training data uses three layouts. To test whether StubGuard works beyond them, I designed two more
that mimic real payroll systems and are never trained on: side-by-side earnings and deduction tables,
labels printed above their values, dollar signs, deductions written as "312.45-", month-name dates,
two-digit years, "Last, First" names, hours before rate, and labels like "Federal W/H" or "FICA - Soc Sec".

| On the two unfamiliar layouts | Old reader | New reader |
|---|---|---|
| Fields read correctly (pay, taxes, YTD, dates, EIN, IDs) | 0% on most fields | 100% on every field |
| Genuine stubs wrongly flagged | 100% | 0% |
| Forgeries flagged | meaningless (everything was) | 90% and 92% |

The new reader finds column headers and assigns each number to the column it sits under, splits lines
into several label-and-value groups so side-by-side tables work, and pairs labels with values printed
below them. Full table: [reports/layouts.md](reports/layouts.md). Reproduce with
`python scripts/evaluate_layouts.py`.

## Red team

I attacked the detector as an informed forger would ([docs/RED_TEAM.md](docs/RED_TEAM.md)). It found a
real bug: the model had learned "no metadata = fake," so **47% of genuine stubs with stripped metadata
were flagged**. After adding such documents to training, that dropped to 0%. It also showed that perfect
math is only caught with a second source of truth: 0-4% from the document alone, but 100% with the
person's previous pay stub or the employer's records.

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

## Security

StubGuard processes files from untrusted people, so the server assumes any upload could be hostile.

- **Isolation:** each document is analyzed in a separate worker process with a time limit. A file that
  makes the PDF parser hang is stopped and its worker replaced; the server keeps running.
- **Limits:** oversized uploads are refused before they're read; images over 40 million pixels
  (decompression bombs) and absurdly large PDF pages are refused.
- **Real file types:** the file's first bytes must match its extension, so a renamed program can't pose as a PDF.
- **Headers:** a strict Content Security Policy (scripts only from the site itself), no framing,
  no MIME sniffing, no referrer.
- **Rate limiting** per client, and logs that record a document's hash, never its name or contents.
- **Data:** results and page images are kept in a private cache directory, keyed by the file's hash,
  and the oldest are removed automatically.

Settings, all optional:

| Variable | Default | Meaning |
|---|---|---|
| `STUBGUARD_MAX_MB` | 20 | Largest upload |
| `STUBGUARD_TIMEOUT` | 30 | Seconds allowed per document |
| `STUBGUARD_WORKERS` | up to 4 | Worker processes |
| `STUBGUARD_RATE` | 120 | Checks per client per minute |
| `STUBGUARD_CACHE_DIR` | system temp folder | Where results and page images are cached |
| `STUBGUARD_CACHE_ITEMS` | 500 | How many documents to keep cached |

## Development

```bash
pip install -r requirements-dev.txt      # ruff and mypy, pinned
ruff check . && ruff format --check .    # lint and formatting
mypy                                     # types
pytest                                   # 130 Python tests

cd frontend
npm run typecheck && npm run lint        # TypeScript (strict) and ESLint
npm test                                 # 20 frontend tests (Vitest)
```

CI runs all of these on every push. `pre-commit install` runs the Python checks before each commit.

## Run the demo online

The repo includes a `Dockerfile` that builds the website and runs the server with OCR installed. It
deploys as-is on any host that runs Docker images, for example:

- **Render:** the repo includes a `render.yaml` blueprint. In Render choose New, then Blueprint, and pick
  this repo. The free tier works; free services sleep after 15 minutes idle, so the first visit after that
  takes a moment.
- **Hugging Face Spaces:** create a Docker Space, push this repo to it, and add `app_port: 8000` to the
  Space's README settings.

To try the container locally: `docker build -t stubguard . && docker run -p 8000:8000 stubguard`.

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
  service.py        analysis as run inside an isolated worker process
synth/              synthetic data: payroll.py, render.py, layouts.py (held-out layouts), forge.py, bank.py, generate.py
scripts/            build_features, train, evaluate, evaluate_bank, evaluate_layouts, red_team, make_samples
app.py              FastAPI server: the JSON API, and serves the website
frontend/           React + TypeScript website (Vite); src/ is the code, dist/ is the built site
  src/types.ts      the API's response shapes, shared by every component
  src/hooks/        batch queue logic, kept apart from the page that shows it
tests/              130 Python tests: rules, reader, forensics, API and security
samples/            demo documents and a demo payroll registry
models/             trained classifier
reports/, docs/     evaluation reports, red-team write-up, screenshots
.github/workflows/  CI: lint, types and tests for Python and the website, then a build
pyproject.toml      ruff, mypy and pytest settings
Dockerfile          one image for the website, API and OCR
render.yaml         one-click deploy on Render
```

## Roadmap

- Validate on real, consented documents; test the image path on public tampering datasets such as DocTamper.
- Test the reader on real, consented stubs from major payroll providers, and add more documents (W-2s, benefit letters).
- Replace error level analysis with a trained image-manipulation detector.

## Notes

Withholding in the generator uses simplified federal brackets and approximate state rates, good for
plausibility checks but not real withholding tables. Social Security and Medicare follow the statute, with
wage bases for 2024-2027 in `stubguard/constants.py`.