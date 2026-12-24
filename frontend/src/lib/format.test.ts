import { describe, expect, it } from "vitest";
import { payStub } from "../test/fixtures";
import { caseSummary, money, reportJson, toCsv } from "./format";

describe("format", () => {
  it("formats money, including missing values", () => {
    expect(money(1234.5)).toBe("$1,234.50");
    expect(money(null)).toBe("-");
  });

  it("writes a case summary with the verdict, reasons and figures", () => {
    const text = caseSummary(payStub());
    expect(text).toContain("Strong signs this document was altered");
    expect(text).toContain("1. [Strong] Gross $1,811.25");
    expect(text).toContain("2. [Weak] Last written by a PDF editor");
    expect(text).toContain("- Net pay: $3,286.59");
    expect(text).toContain("not an eligibility decision");
  });

  it("leaves page images out of the JSON report", () => {
    const json = JSON.parse(reportJson(payStub()));
    expect(json.page).toBeUndefined();
    expect(json.reasons).toHaveLength(2);
  });

  it("quotes CSV values safely", () => {
    const csv = toCsv([{ name: 'a "b".pdf', kind: "Pay stub", risk: 90, band: "High", reason: "x, y" }]);
    expect(csv.split("\n")[1]).toBe('"a ""b"".pdf","Pay stub","90","High","x, y"');
  });
});
