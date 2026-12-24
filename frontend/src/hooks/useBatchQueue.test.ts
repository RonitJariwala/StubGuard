import { describe, expect, it } from "vitest";
import { payStub } from "../test/fixtures";
import type { CrossResult } from "../types";
import { blameMap, withCross } from "./useBatchQueue";

const result = (documents: string[], severity: CrossResult["severity"], message = "m"): CrossResult =>
  ({ check: "ytd_chain", status: "fail", message, involved: documents, documents, severity });

describe("blameMap", () => {
  it("prefers a high-severity blame over a review one for the same document", () => {
    const m = blameMap([result(["a.pdf", "b.pdf"], "review", "first"), result(["a.pdf"], "high", "second")]);
    expect(m["a.pdf"]).toEqual({ message: "second", severity: "high" });
    expect(m["b.pdf"].severity).toBe("review");
  });
});

describe("withCross", () => {
  const low = payStub({ risk_score: 5, risk_band: "low" });

  it("leaves a document alone when nothing blamed it", () => {
    expect(withCross(low, undefined)).toBe(low);
  });

  it("puts the finding first, renumbers the rest and raises the risk", () => {
    const d = withCross(low, { message: "Paycheck missing", severity: "high" });
    expect(d.reasons.map((r) => r.n)).toEqual([1, 2, 3]);
    expect(d.reasons[0].message).toBe("Paycheck missing");
    expect(d.risk_score).toBe(90);
    expect(d.risk_band).toBe("high");
  });

  it("sends a document to review when it can't tell which one is wrong", () => {
    const d = withCross(low, { message: "Disagree", severity: "review" });
    expect([d.risk_score, d.risk_band]).toEqual([50, "review"]);
  });
});
