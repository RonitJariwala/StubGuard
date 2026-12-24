import { useEffect, useState } from "react";

const SECTIONS = [
  ["process", "What happens when you check a document"], ["checks", "The checks in detail"],
  ["result", "Reading the result"], ["accuracy", "How accurate it is"], ["limits", "What it can't do"],
  ["privacy", "Privacy and fairness"], ["glossary", "Glossary"],
];

const STEPS = [
  ["Read the document",
    "StubGuard reads every number from the PDF along with where it sits on the page and which typeface it uses. " +
    "Photos and scans are read with OCR (optical character recognition)."],
  ["Check the numbers",
    "Payroll software never gets arithmetic or tax rates wrong, so StubGuard re-does the math: earnings must add " +
    "up to gross pay, gross minus deductions must equal net pay, taxes must match the rates set by law, and " +
    "year-to-date totals must fit the date. On bank statements, every running balance must reconcile."],
  ["Look for signs of editing",
    "Separately from what the document says, StubGuard looks at how the file was made: numbers typed over hidden " +
    "ones, white boxes covering text, amounts in a different typeface, and earlier versions saved inside the file."],
  ["Weigh the evidence",
    "Each failed check adds evidence. Strong checks count for more than weak ones, and a model trained on known " +
    "forgeries weighs the combination. The result is a risk score from 0 to 100 with every reason listed."],
  ["Compare and confirm",
    "Where possible, StubGuard compares documents with each other and with the employer's payroll records. This " +
    "catches fakes whose math is perfect, which no check on a single document can."],
];

const CHECKS = [
  ["Arithmetic", "Strong",
    "Earnings lines must add up to gross pay, deduction lines to total deductions, and gross minus deductions must " +
    "equal net pay. For hourly pay, hours times rate must equal the amount.",
    "Most quick edits change one number and forget the others, so the totals stop adding up.",
    "A forger who recalculates every total passes this check."],
  ["Tax rules", "Strong",
    "Social Security must be 6.2% of wages (up to $184,500 in 2026 and $192,300 in 2027) and Medicare 1.45% (plus " +
    "0.9% on wages above $200,000 for the year). Nine states have no tax on wages, so state tax can't appear there. " +
    "Federal withholding must fall in a possible range.",
    "Someone who changes their pay rarely recalculates the taxes, so the rates come out wrong.",
    "Federal and state withholding depend on personal choices, so they're only checked loosely."],
  ["Year-to-date totals", "Strong",
    "Year-to-date pay must fit the number of paydays so far this year, can never be less than this paycheck, " +
    "and must balance just like the paycheck itself.",
    "A lowered paycheck leaves a year-to-date total that's too high for the date, which is impossible.",
    "A total that's too low can just mean the person started mid-year, so that only counts as a weak signal."],
  ["Dates and employer ID", "Strong",
    "Pay periods must have the right length for the pay schedule, payday must fall at or shortly after the end of " +
    "the period, and the employer ID (EIN) must use a prefix the IRS has actually issued.",
    "Made-up stubs often pick dates and ID numbers that look plausible but can't be real.",
    "A payday on a weekend counts only as a weak signal."],
  ["File evidence", "Strong and weak",
    "StubGuard recovers earlier versions saved inside an edited PDF and compares the amounts. It also finds text " +
    "typed over hidden text, white boxes covering values, and amounts in a different typeface or out of line.",
    "Most PDF editors save changes on top of the original, so the original stays in the file.",
    "Which program saved the file, and whether it was saved twice, are weak signals: people re-save documents " +
    "for innocent reasons. Printing to PDF can erase edit history."],
  ["Bank statements", "Strong",
    "Each balance must equal the previous balance plus deposits minus withdrawals, and the summary totals must match " +
    "the transactions.",
    "Changing one deposit without recalculating every later balance breaks the chain at that row.",
    "A statement that was edited, fully re-balanced and printed to PDF is consistent on its own."],
  ["Across documents", "Strong",
    "Each paycheck on a pay stub should appear as a deposit on the same person's bank statement. Consecutive pay " +
    "stubs must agree: last period's year-to-date totals plus this period's pay must equal this period's totals.",
    "An edit that looks consistent on one document usually breaks the link to another.",
    "When two documents disagree, either could be the altered one. If one matches employer records, the other is " +
    "flagged; otherwise both go to review."],
  ["Employer records", "Strongest",
    "Gross and net pay are compared with what the employer's payroll system actually paid on that date.",
    "This is the only check a fake with perfect math can't pass.",
    "It only works for employers covered by the payroll data source. This demo uses simulated records for the " +
    "sample employers."],
  ["Pattern model", "Supporting",
    "A gradient-boosted model, trained on 1,200 synthetic pay stubs, weighs all the clues together, including weak " +
    "ones. Its estimate is averaged with the rule score.",
    "It notices combinations of small signals that no single rule would flag.",
    "It's trained on synthetic data, so it never decides on its own, and it isn't used on photos."],
];

const ACCURACY = [
  ["Altered pay stubs flagged for review", "91.7%"],
  ["Altered pay stubs flagged, with employer records", "97.8%"],
  ["Genuine pay stubs wrongly flagged", "0%"],
  ["Stubs with income lowered, flagged", "96.3%"],
  ["Stubs with income raised, flagged", "84.1%"],
  ["Edits caught when that kind of edit was never seen in training", "100%"],
  ["Fakes with correct math: document alone, then with employer records", "63.9%, then 94.4%"],
  ["Genuine bank statements wrongly flagged", "0%"],
  ["Bank statements with a retyped deposit, flagged", "100%"],
  ["Fields read correctly on two layouts never used in training", "100%"],
  ["Genuine stubs wrongly flagged on those two layouts", "0%"],
];

const GLOSSARY = [
  ["Gross pay", "Pay before anything is taken out."],
  ["Deductions", "Taxes and other amounts taken out of gross pay, such as retirement contributions or health insurance."],
  ["Net pay", "What's left after deductions; the amount actually paid to the person."],
  ["Year-to-date (YTD)", "The running total of each amount since the start of the calendar year."],
  ["FICA", "Social Security and Medicare taxes, which every employer withholds at rates set by law."],
  ["EIN", "Employer identification number, the nine-digit number the IRS gives each employer."],
  ["Pay frequency", "How often someone is paid: weekly, every two weeks (biweekly), twice a month (semimonthly) or monthly."],
  ["Incremental save", "A way PDF editors save changes by adding them to the end of the file, which leaves the earlier version inside."],
  ["OCR", "Optical character recognition: reading text from a photo or scan."],
];

function Contents() {
  const [current, setCurrent] = useState(SECTIONS[0][0]);
  useEffect(() => {
    const seen = new IntersectionObserver((entries) => {
      const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible[0]) setCurrent(visible[0].target.id);
    }, { rootMargin: "-80px 0px -60% 0px" });
    SECTIONS.forEach(([id]) => { const el = document.getElementById(id); if (el) seen.observe(el); });
    return () => seen.disconnect();
  }, []);
  return (
    <nav className="toc" aria-label="On this page">
      <p>On this page</p>
      <ol>
        {SECTIONS.map(([id, label]) => (
          <li key={id}>
            <a href={`#/how`} aria-current={current === id}
               onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); }}>
              {label}
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}

export default function HowItWorks() {
  return (
    <div className="how">
    <article className="prose">
      <h1>How StubGuard works</h1>
      <p className="lede">People applying for benefits prove their income with pay stubs and bank statements. Editing a
        PDF takes seconds, and AI can now produce a convincing fake from scratch. StubGuard helps the person reviewing
        those documents decide which ones need a closer look, and shows them why.</p>

      <h2 id="process">What happens when you check a document</h2>
      <ol className="steps">
        {STEPS.map(([title, text]) => (
          <li key={title}><div><h3>{title}</h3><p>{text}</p></div></li>
        ))}
      </ol>

      <h2 id="checks">The checks in detail</h2>
      <p>Strong checks fail only when something is genuinely wrong. Weak signals also appear on genuine documents, so they
        matter only alongside strong evidence.</p>
      <div className="accordion">
        {CHECKS.map(([title, strength, what, why, limit]) => (
          <details key={title}>
            <summary><span>{title}</span><span className="tag">{strength}</span></summary>
            <dl>
              <dt>What it checks</dt><dd>{what}</dd>
              <dt>Why forgers get caught</dt><dd>{why}</dd>
              <dt>Its limits</dt><dd>{limit}</dd>
            </dl>
          </details>
        ))}
      </div>

      <h2 id="result">Reading the result</h2>
      <div className="bands">
        <div className="band-row band-low"><strong>Low, 0 to 29</strong><span>Nothing suggests tampering. Process normally.</span></div>
        <div className="band-row band-review"><strong>Review, 30 to 69</strong><span>Something didn't add up. Ask for another
          document or confirm income with the employer.</span></div>
        <div className="band-row band-high"><strong>High, 70 to 100</strong><span>Strong evidence of alteration. Confirm
          income directly with the employer before deciding.</span></div>
      </div>
      <p>Every failed check adds to the score, and strong checks count for more than weak ones; a weak signal counts for
        about a third of its weight. When the pattern model is on, its estimate is averaged with the rule score. A
        mismatch with employer records always makes a document high risk. A match lowers the score, but a document that
        still shows signs of editing stays in review.</p>
      <p>Each reason is numbered and marked on the page, so the reviewer can see the evidence instead of taking the score
        on trust.</p>

      <h2 id="accuracy">How accurate it is</h2>
      <p>Measured on 1,200 synthetic documents, with 30% held back from training. "Flagged" means a score of 30 or more.</p>
      <div className="table-wrap results">
        <table>
          <thead><tr><th>Measure</th><th className="r">Result</th></tr></thead>
          <tbody>{ACCURACY.map(([m, r]) => <tr key={m}><td>{m}</td><td className="r">{r}</td></tr>)}</tbody>
        </table>
      </div>
      <p>These documents come from synthetic pay stub layouts. Real documents vary far more, so expect lower numbers
        until StubGuard is tested on real, consented documents.</p>

      <h2 id="limits">What it can't do</h2>
      <p>A fake with perfect math passes every check on the document itself, so a low score is not proof that a document is
        genuine. Only a second source of truth, such as the employer's records or the person's previous pay stub, catches
        those. StubGuard reads layouts by their column headers and read two layouts it had never seen without errors, but
        unusual designs may still need the optional vision extractor.
        On photos, it can check the numbers but finds fewer signs of editing.</p>

      <h2 id="privacy">Privacy and fairness</h2>
      <p>Uploaded files are analyzed in memory and not stored. When a reviewer records an outcome, only the check results are
        saved, never the document or personal details. The score is a reason to look closer and never a decision about
        anyone's eligibility. When two documents disagree and neither is confirmed, both go to review rather than
        guessing which one is wrong.</p>

      <h2 id="glossary">Glossary</h2>
      <dl className="glossary">
        {GLOSSARY.map(([term, def]) => (
          <div key={term}><dt>{term}</dt><dd>{def}</dd></div>
        ))}
      </dl>
    </article>
    <Contents />
    </div>
  );
}
