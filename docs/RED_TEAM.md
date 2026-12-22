# Red-teaming StubGuard

I attacked my own detector the way an informed forger would: someone who has read this repo and knows
which checks exist. The goal was to find what gets through, fix what could be fixed, and be honest about
what can't. Reproduce with `python scripts/red_team.py --n 25`.

## Attacks and results

"Caught" means a risk score of 30 or more (flagged for human review). 25 attempts per attack. The middle
columns show the document checked on its own, before and after the metadata fix in finding 1. The last two
add one more source of truth each: the person's previous genuine pay stub (for example, one already on file
from their last certification), or the employer's payroll records.

| Attack | What the forger does | Alone, before fix | Alone, after fix | + previous stub | + employer records |
|---|---|---|---|---|---|
| Recompute everything | Regenerates the stub at a lower salary with correct taxes and YTD | 4% | 0% | 100% | 100% |
| Lower pay, keep YTD | Lowers pay and recomputes this period's taxes, leaves YTD untouched | 84% | 100% | 100% | 100% |
| Raise pay, keep YTD | Same, but raises pay | 8% | 40% | 100% | 100% |
| Lower pay, patch YTD | Also adjusts every YTD figure by this period's change | 88% | 92% | 92% | 100% |
| Perfect cover-and-retype | White box and retype with matched font, size and alignment | 100% | 100% | - | 100% |
| Recompute, strip metadata | Like "recompute everything", plus removes all PDF metadata | 100% | 4% | 100% | 100% |
| Flatten to an image | Edits, then converts the PDF to a picture so no text layer is left | 100% | 100% | - | 100% |

## Finding 1: a "perfect" score was hiding a false-positive bug

The stripped-metadata attack was caught 100% of the time, which looked great until I asked *why*. None of
the genuine training documents ever lacked metadata, so the model had learned "no metadata = fake." Real
portals and privacy tools strip metadata from genuine documents all the time.

I tested it directly: **14 of 30 genuine pay stubs (47%) were flagged** once their metadata was removed.

**Fix:** added genuine documents with stripped metadata to the training data and retrained. Afterwards
**0 of 30** genuine stripped stubs were flagged, and the attack's detection rate fell to 4%: it's now
caught only when the math gives it away, which is correct.

This is the second time the project hit shortcut learning (the first was trusting the "Producer" field).
Lesson: when a detector is *too* good at something, check whether it's right for the right reason.

## Finding 2: raising pay with untouched YTD slips through

If a forger raises this period's pay but leaves year-to-date totals alone, YTD looks too *low* for the
date. That's also what a mid-year hire or a recent raise looks like, so the YTD rule only warns. Lowering
pay makes YTD too *high*, which is impossible, so that version is caught 80-88% of the time.

For benefits fraud, where people lower their income, this matters less. It does matter for loan and rental
fraud. Employer records catch it every time, and so does finding 5.

## Finding 3: perfect math needs verification at the source

A forger who regenerates the whole stub with correct payroll math leaves nothing inside the document to
find (0-4%). Only checking against the employer's records catches it (100%). This is the strongest
argument for the "verify once, apply everywhere" approach in YC's request: document forensics raises the
cost of fraud, and source verification closes the gap.

## Finding 4: flattening to an image doesn't help the forger

Turning an edited PDF into a picture destroys the text-layer evidence (hidden text, fonts, edit history),
but OCR still reads the numbers, and the arithmetic still doesn't add up.

## Finding 5: two pay stubs must agree with each other

Consecutive stubs from one person are linked: last period's year-to-date totals plus this period's pay must
equal this period's year-to-date totals. With the genuine previous stub available, the attacks that beat the
document checks (raising pay, recomputing everything, stripping metadata) are caught every time.

The limit: a forger who adjusts every YTD figure by exactly this period's change produces numbers that are
consistent with the previous stub, so this check can't catch "lower pay, patch YTD". Employer records still do.

When two documents disagree, StubGuard can't always tell which one is altered. If one of them matches the
employer's payroll records, the other is flagged; otherwise both go to review, so a genuine document is
never singled out by a guess.

## What I'd test next

- Hourly workers with varying hours, where YTD checks are looser.
- Multi-page stubs and statements.
- Bank statement attacks beyond deposit edits, like inserting fake transactions that net to zero.
- Attacks on the model itself: searching for feature combinations that lower the score.
