const STEPS = [
  ["Read the document", "Numbers are read from the PDF's text layer, with their exact position and typeface. Photos and scans are read with OCR."],
  ["Check the numbers", "Payroll software never gets arithmetic or tax rates wrong. Earnings must add up to gross pay, gross minus deductions must equal net pay, Social Security must be 6.2% and Medicare 1.45% of wages, and year-to-date totals must match how many paydays have passed. On bank statements, every running balance must reconcile."],
  ["Look for signs of editing", "Edits leave traces: a number typed over a hidden one, a white box covering text, an amount in a slightly different typeface or out of line with its column. When a PDF editor saved changes on top of the original, the original is still inside the file, and StubGuard recovers it."],
  ["Weigh the clues together", "A model trained on synthetic genuine and altered pay stubs combines all of these signals, including weak ones that mean little on their own."],
  ["Compare documents with each other", "One person's documents have to agree. Last period's year-to-date totals plus this period's pay must equal this period's totals, and every paycheck must appear as a deposit on their bank statement. Edits that look consistent on their own usually break here."],
  ["Confirm at the source", "Where the employer's payroll records are available, gross and net pay are compared with what was actually paid. This catches fakes whose math is perfect, and decides which document is wrong when two disagree."],
];

export default function HowItWorks() {
  return (
    <article className="prose">
      <h1>How StubGuard works</h1>
      <p className="lede">People applying for benefits prove their income with pay stubs and bank statements.
        Editing a PDF takes seconds, and AI can now produce a convincing fake from scratch. StubGuard helps the
        person reviewing those documents decide which ones need a closer look.</p>

      <h2>What it checks</h2>
      <ol className="steps">
        {STEPS.map(([title, text]) => (
          <li key={title}><div><h3>{title}</h3><p>{text}</p></div></li>
        ))}
      </ol>

      <h2>Reading the result</h2>
      <p><strong className="status-pass">Low</strong> means nothing suggests tampering.{" "}
        <strong className="status-warn">Review</strong> means something didn't add up: ask for another document or
        confirm with the employer. <strong className="status-fail">High</strong> means strong evidence of
        alteration: confirm income directly with the employer.</p>
      <p>Every reason is numbered and marked on the page, so the reviewer can see the evidence for themselves.</p>

      <h2>How well it works</h2>
      <p>Measured on 1,200 synthetic pay stubs, 30% held out from training.</p>
      <div className="table-wrap results">
        <table>
          <thead><tr><th>Measure</th><th className="r">Result</th></tr></thead>
          <tbody>
            <tr><td>Altered stubs flagged, document checks only</td><td className="r">91.7%</td></tr>
            <tr><td>Altered stubs flagged, with employer records</td><td className="r">97.8%</td></tr>
            <tr><td>Genuine stubs wrongly flagged</td><td className="r">0%</td></tr>
            <tr><td>Lowered income flagged</td><td className="r">96%</td></tr>
            <tr><td>Edits caught when that kind of edit was never seen in training</td><td className="r">100%</td></tr>
          </tbody>
        </table>
      </div>

      <h2>What it can't do</h2>
      <p>A carefully made fake with correct math can pass every check on the document itself, so a low score is not
        proof that a document is genuine. That's why checking against employer records matters. People also re-save,
        merge and photograph documents for innocent reasons, so those signals are treated as weak.</p>
      <p>The result is a reason to look closer. It is never a decision about anyone's eligibility.</p>

      <h2>Privacy</h2>
      <p>Uploaded files are analyzed in memory and not stored. When a reviewer records an outcome, only the check
        results are saved, never the document or personal details. Every sample in this demo is synthetic.</p>
    </article>
  );
}
