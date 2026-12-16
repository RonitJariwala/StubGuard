# StubGuard evaluation

Dataset: 1200 synthetic documents (600 genuine, 600 forged).

## 1. Held-out split (30%)

Threshold = 'flag for review' (score >= 30).

| Scorer | ROC AUC | Precision | Recall | F1 | False-positive rate |
|---|---|---|---|---|---|
| rules+forensics | 0.957 | 0.994 | 0.872 | 0.929 | 0.006 |
| ml | 0.990 | 0.961 | 0.950 | 0.955 | 0.039 |
| blended | 0.986 | 0.983 | 0.944 | 0.963 | 0.017 |

### Recall by forgery type (blended, score >= 30 / >= 70)

| Forgery type | n | Flagged for review | Rated high |
|---|---|---|---|
| clean_edit | 36 | 100.0% | 100.0% |
| overlay_consistent | 36 | 100.0% | 100.0% |
| overlay_net | 36 | 100.0% | 100.0% |
| regen_careful | 36 | 72.2% | 36.1% |
| regen_naive | 36 | 100.0% | 97.2% |

### False positives by genuine variant (blended)

| Genuine variant | n | Flagged for review | Rated high |
|---|---|---|---|
| benign_resave | 24 | 4.2% | 0.0% |
| browser_print | 49 | 0.0% | 0.0% |
| payroll_export | 107 | 1.9% | 0.0% |

### regen_careful: detection depends on leftover tells

| Tells present | n | Flagged for review |
|---|---|---|
| invalid_ein | 3 | 100.0% |
| invalid_ein|period_length | 1 | 100.0% |
| none | 17 | 41.2% |
| period_length | 5 | 100.0% |
| weekend_pay_date | 5 | 100.0% |
| weekend_pay_date|invalid_ein | 2 | 100.0% |
| weekend_pay_date|invalid_ein|period_length | 1 | 100.0% |
| weekend_pay_date|period_length | 2 | 100.0% |

## 2. Leave-one-forgery-type-out

The model never sees the held-out forgery family during training. Rules+forensics don't train, so their numbers show what generalises by construction.

| Held-out type | Rules+forensics recall | ML recall | Blended recall | Blended FPR |
|---|---|---|---|---|
| clean_edit | 100.0% | 64.2% | 100.0% | 0.6% |
| overlay_consistent | 100.0% | 100.0% | 100.0% | 0.6% |
| overlay_net | 100.0% | 100.0% | 100.0% | 0.6% |
| regen_careful | 43.3% | 33.3% | 49.2% | 0.0% |
| regen_naive | 98.3% | 93.3% | 98.3% | 0.6% |

## Caveats

- All documents are synthetic, from three templates. Real pay stubs vary far more; expect lower numbers on real data until you validate on it.
- regen_careful forgeries with no tells are close to undetectable from the document alone. That ceiling is the argument for verifying income at the source.
- The score is for triage: route high scores to a human, never auto-deny.
