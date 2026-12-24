import type { Band, DocResult } from "../types";

export const BANDS: Record<Band, { label: string; title: string; advice: string }> = {
  low: { label: "Low", title: "No signs of tampering found",
    advice: "The numbers are consistent and nothing suggests the file was altered. Process normally." },
  review: { label: "Review", title: "Some checks did not pass",
    advice: "Ask for another recent document or confirm income with the employer before deciding." },
  high: { label: "High", title: "Strong signs this document was altered",
    advice: "Confirm income directly with the employer. Do not rely on this document alone." },
};

export const CATEGORY: Record<string, string> = {
  math: "Arithmetic", statutory: "Tax rules", ytd: "Year-to-date totals", dates: "Dates",
  identity: "Employer ID", forensics: "File evidence", ml: "Pattern model",
  extraction: "Reading the document", verification: "Employer records", bank: "Balances",
  crossdoc: "Across documents",
};

export const STATUS: Record<string, string> = { fail: "Failed", warn: "Weak signal", pass: "Passed", skip: "Didn't run" };

export const money = (v: number | null | undefined) =>
  v == null ? "-" : `$${Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const docKind = (d: DocResult) => (d.doc_type === "bank_statement" ? "Bank statement" : "Pay stub");

export function download(filename: string, text: string, type = "text/plain"): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const stem = (name: string) => name.replace(/\.[^.]+$/, "");

export function caseSummary(doc: DocResult): string {
  const band = BANDS[doc.risk_band];
  const lines = [
    `# StubGuard case summary: ${doc.name}`, "",
    `Checked: ${new Date().toLocaleString()}`, "",
    `**Result: ${band.title}** (risk ${doc.risk_score} of 100, ${band.label.toLowerCase()})`, "",
    `Recommended next step: ${band.advice}`, "", "## Reasons", "",
    ...(doc.reasons.length
      ? doc.reasons.map((r) => `${r.n}. [${r.status === "fail" ? "Strong" : "Weak"}] ${r.message}`)
      : ["No checks failed."]),
    "", "## Figures read from the document", "",
  ];
  if (doc.doc_type === "bank_statement") {
    const ex = doc.extracted;
    lines.push(`- Account holder: ${ex.holder}`, `- Period: ${ex.period_start} to ${ex.period_end}`,
      `- Beginning balance: ${money(ex.opening)}`, `- Ending balance: ${money(ex.closing)}`,
      `- Transactions: ${ex.txns.length}`);
  } else {
    const ex = doc.extracted;
    lines.push(`- Employee: ${ex.employee}`, `- Pay date: ${ex.pay_date}`,
      `- Pay period: ${ex.period_start} to ${ex.period_end} (${ex.pay_frequency})`,
      `- Gross pay: ${money(ex.gross?.current)}`, `- Net pay: ${money(ex.net?.current)}`,
      `- Work state: ${ex.work_state}`);
  }
  lines.push("", "_This summary supports a human review. It is not an eligibility decision, and a low " +
    "score does not prove a document is genuine._");
  return lines.join("\n");
}

export function reportJson(doc: DocResult): string {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { page, original, ...rest } = doc;
  return JSON.stringify(rest, null, 2);
}

export interface QueueRow {
  name: string;
  kind: string;
  risk: number | null;
  band: string | undefined;
  reason: string;
}

export function toCsv(rows: QueueRow[]): string {
  const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const head = ["Document", "Type", "Risk", "Band", "Main reason"];
  return [head.map(esc).join(","),
    ...rows.map((r) => [r.name, r.kind, r.risk, r.band, r.reason].map(esc).join(","))].join("\n");
}
