# StubGuard evaluation

Dataset: 1200 synthetic documents (600 genuine, 600 forged).

## 1. Held-out split (30%)

Threshold = 'flag for review' (score >= 30).

| Scorer | ROC AUC | Precision | Recall | F1 | False-positive rate |
|---|---|---|---|---|---|
| rules+forensics | 0.955 | 1.000 | 0.861 | 0.925 | 0.000 |
| ml | 0.983 | 0.960 | 0.922 | 0.941 | 0.039 |
| blended | 0.982 | 1.000 | 0.917 | 0.957 | 0.000 |

### Recall by forgery type (blended, score >= 30 / >= 70)

| Forgery type | n | Flagged for review | Rated high |
|---|---|---|---|
| clean_edit | 36 | 100.0% | 100.0% |
| overlay_consistent | 36 | 100.0% | 100.0% |
| overlay_net | 36 | 100.0% | 100.0% |
| regen_careful | 36 | 63.9% | 36.1% |
| regen_naive | 36 | 94.4% | 88.9% |

### False positives by genuine variant (blended)

| Genuine variant | n | Flagged for review | Rated high |
|---|---|---|---|
| benign_resave | 18 | 0.0% | 0.0% |
| browser_print | 42 | 0.0% | 0.0% |
| metadata_stripped | 18 | 0.0% | 0.0% |
| payroll_export | 102 | 0.0% | 0.0% |

### Raised vs. lowered income (blended, score >= 30)

| Direction | n | Flagged for review |
|---|---|---|
| raised | 63 | 84.1% |
| lowered | 81 | 96.3% |

### regen_careful: detection depends on leftover tells

| Tells present | n | Flagged for review |
|---|---|---|
| invalid_ein | 3 | 100.0% |
| invalid_ein|period_length | 1 | 100.0% |
| none | 15 | 13.3% |
| period_length | 5 | 100.0% |
| weekend_pay_date | 8 | 100.0% |
| weekend_pay_date|invalid_ein | 2 | 100.0% |
| weekend_pay_date|period_length | 2 | 100.0% |

## 2. Leave-one-forgery-type-out

The model never sees the held-out forgery family during training. Rules+forensics don't train, so their numbers show what generalises by construction.

| Held-out type | Rules+forensics recall | ML recall | Blended recall | Blended FPR |
|---|---|---|---|---|
| clean_edit | 100.0% | 77.5% | 100.0% | 3.3% |
| overlay_consistent | 100.0% | 98.3% | 100.0% | 3.3% |
| overlay_net | 100.0% | 100.0% | 100.0% | 2.8% |
| regen_careful | 42.5% | 28.3% | 44.2% | 1.7% |
| regen_naive | 98.3% | 86.7% | 98.3% | 2.8% |

## 3. With employer verification

A simulated payroll data source covers 69% of documents (employers outside it can't be checked). Same held-out split as section 1.

| | Recall | False-positive rate |
|---|---|---|
| Without verification | 91.7% | 0.0% |
| With verification | 97.8% | 0.0% |

| Forgery type | Without | With verification |
|---|---|---|
| clean_edit | 100.0% | 100.0% |
| overlay_consistent | 100.0% | 100.0% |
| overlay_net | 100.0% | 100.0% |
| regen_careful | 63.9% | 94.4% |
| regen_naive | 94.4% | 94.4% |

## Caveats

- All documents are synthetic, from three templates. Real pay stubs vary far more; expect lower numbers on real data until you validate on it.
- regen_careful forgeries with no tells are close to undetectable from the document alone; employer verification is what closes that gap, but only for covered employers.
- The score is for triage: route high scores to a human, never auto-deny.
