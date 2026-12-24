import type { Reason } from "../types";

// "Why this matters" text for each kind of finding. Specific checks first, then a fallback per category.
const CHECKS: Record<string, string> = {
  "math.net_equation":
    "Net pay is always gross pay minus deductions. Payroll software does this subtraction itself, so a net " +
    "pay that doesn't match almost always means the number was typed in by hand.",
  "math.earnings_sum":
    "Gross pay is the sum of the earnings lines above it (salary, regular hours, overtime, bonus). If the lines " +
    "don't add up to the total, one of them was changed without updating the other.",
  "math.deductions_sum":
    "Total deductions must equal the deduction lines added together. A mismatch means a line or the total was edited.",
  "math.hours_x_rate":
    "For hourly pay, hours multiplied by the rate must equal the amount on that line. Editing the amount " +
    "without changing the hours, or the other way round, breaks this.",
  "statutory.social_security_rate":
    "By law, the employee's Social Security tax is 6.2% of wages, up to a yearly wage cap ($184,500 in 2026). " +
    "Payroll systems apply it exactly. When someone changes their pay, they usually leave the old tax amount, " +
    "so it no longer comes to 6.2%.",
  "statutory.medicare_rate":
    "The employee's Medicare tax is 1.45% of all wages, plus an extra 0.9% once wages for the year pass " +
    "$200,000. Like Social Security, it's applied exactly, so an edited pay amount makes the rate look wrong.",
  "statutory.ss_medicare_ratio":
    "Social Security (6.2%) divided by Medicare (1.45%) is always about 4.28, whatever the wage. A different " +
    "ratio means one of the two taxes was changed.",
  "statutory.state_tax":
    "Nine states don't tax wages: Alaska, Florida, Nevada, New Hampshire, South Dakota, Tennessee, Texas, " +
    "Washington and Wyoming. State income tax withheld for someone working there is a sign the stub was " +
    "made up rather than produced by payroll.",
  "statutory.federal_tax":
    "Federal withholding varies with each person's W-4, but it can't be negative or more than the top tax " +
    "rate of the wages. Outside that range, the figure can't be real.",
  "ytd.periods_consistency":
    "Year-to-date pay adds up every paycheck since January. For regular pay, it should be roughly this " +
    "paycheck times the number of paydays so far. A total that's too high for the date is impossible; one that's " +
    "too low can just mean the person started mid-year, so that only counts as a weak signal.",
  "ytd.net_equation":
    "Year-to-date net pay must equal year-to-date gross minus year-to-date deductions, for the same reason " +
    "the paycheck itself must balance.",
  "ytd.not_below_current":
    "A year-to-date total includes this paycheck, so it can never be smaller than the amount for this period.",
  "ytd.social_security_cap":
    "Social Security stops once wages reach the yearly cap, so year-to-date Social Security can't exceed 6.2% " +
    "of that cap.",
  "dates.pay_period":
    "Pay periods have fixed lengths (7 days for weekly, 14 for biweekly, about half a month for semimonthly), " +
    "and payday falls at or shortly after the end of the period, on a business day. Made-up stubs often get " +
    "these wrong.",
  "identity.ein":
    "An employer identification number starts with a two-digit prefix. Some prefixes, such as 07, 08, 09 and " +
    "17, have never been issued by the IRS, so a stub using one wasn't produced for a real employer.",
  "forensics.revision_diff":
    "Most PDF editors save changes on top of the original instead of replacing it, so the earlier version stays " +
    "inside the file. StubGuard recovers it and compares the amounts. This is the strongest evidence there is: " +
    "you can see exactly what was changed.",
  "forensics.text_over_text":
    "A common edit is to cover a number and type a new one on top. On screen only the new number shows, but " +
    "the original is still in the file underneath.",
  "forensics.white_box_cover":
    "A small white box sitting over text, with new text on top of it, is how many quick edits are made. The " +
    "box hides the original value without deleting it.",
  "forensics.font_mismatch":
    "Payroll software prints every amount in the same typeface. An amount in a different typeface was usually " +
    "added later by an editor that substituted its own font.",
  "forensics.size_mismatch":
    "Amounts are printed at a few fixed sizes. One amount at a size used nowhere else suggests it was retyped. " +
    "On its own this is a weak signal.",
  "forensics.misaligned_amounts":
    "Payroll software lines amounts up exactly along each column's right edge. An amount a few points out of " +
    "line was usually placed by hand.",
  "forensics.incremental_updates":
    "The file was saved more than once. That's common and harmless, for example when someone merges or " +
    "compresses a PDF, so it only matters next to other evidence.",
  "forensics.producer":
    "The file records which program last wrote it. A PDF editor or word processor isn't proof of anything, " +
    "since people re-save documents for good reasons, but it adds weight to other findings.",
  "forensics.modified_after_creation":
    "The file was changed after it was first created. Like other file details, this is a weak signal on its own.",
  "forensics.ela":
    "On photos and scans, a part of the image that was edited and re-saved can compress differently from the " +
    "rest. This check is unreliable, so it only ever counts as a weak signal.",
  "verify.employer_records":
    "The figures were compared with what the employer's payroll system actually paid for this pay date. " +
    "A mismatch means the document doesn't show what was really paid. This catches fakes whose math is perfect.",
  "ml.classifier":
    "A model trained on 1,200 synthetic pay stubs, genuine and altered, weighs all the clues together, " +
    "including weak ones. It's blended with the rule checks and never decides on its own.",
  "bank.running_balance":
    "Each row's balance must equal the previous balance plus deposits minus withdrawals. Changing one amount " +
    "without recalculating every balance after it breaks the chain at that row.",
  "bank.summary_equation":
    "The beginning balance plus total deposits minus total withdrawals must equal the ending balance.",
  "bank.totals":
    "The deposit and withdrawal totals in the summary must equal the transactions listed below them.",
  "bank.ending_matches_last_row":
    "The ending balance in the summary must match the balance after the last transaction.",
  "bank.dates":
    "Transactions must fall inside the statement period and be listed in date order.",
  crosscheck:
    "One person's documents have to agree with each other. Each paycheck should appear as a deposit on their " +
    "bank statement, and each pay stub's year-to-date totals should equal the previous stub's totals plus this " +
    "period's pay. When one document is confirmed by employer records, the other is the one flagged; " +
    "otherwise both go to review, because either could be the altered one.",
};

const CATEGORIES: Record<string, string> = {
  math: CHECKS["math.net_equation"],
  statutory: CHECKS["statutory.social_security_rate"],
  ytd: CHECKS["ytd.periods_consistency"],
  dates: CHECKS["dates.pay_period"],
  identity: CHECKS["identity.ein"],
  forensics: "Edits leave traces in how a file was made, separate from what it says.",
  verification: CHECKS["verify.employer_records"],
  bank: CHECKS["bank.running_balance"],
  crossdoc: CHECKS.crosscheck,
  ml: CHECKS["ml.classifier"],
};

export function explain(reason: Pick<Reason, "check_id" | "category">): string | null {
  return CHECKS[reason.check_id] || CHECKS[reason.check_id?.split(".")[0]] || CATEGORIES[reason.category] || null;
}
