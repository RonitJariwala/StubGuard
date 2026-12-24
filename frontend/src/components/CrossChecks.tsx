import type { CrossResult } from "../types";

export default function CrossChecks({ results }: { results: CrossResult[] }) {
  if (!results.length) return null;
  return (
    <section className="cross">
      <h2>Across documents</h2>
      <p className="muted">
        A person's documents have to agree with each other. Each paycheck should appear as a deposit on their bank
        statement, and each pay stub's year-to-date totals should equal the previous stub's totals plus this period's
        pay. These catch edits that look consistent on their own. When one document is confirmed by employer records,
        the other is the one flagged; otherwise both go to review.
      </p>
      <ul>
        {results.map((c, i) => (
          <li key={i}>
            <span
              className={`badge ${c.status !== "fail" ? "pass" : c.severity === "high" ? "fail" : "warn"}`}
              aria-label={c.status === "fail" ? "Problem" : "Matched"}
            >
              {c.status === "fail" ? "!" : "✓"}
            </span>
            <p>{c.message}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
