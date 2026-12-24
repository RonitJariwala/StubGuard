import type { DocResult } from "../types";

export function payStub(overrides: Partial<DocResult> = {}): DocResult {
  return {
    id: "a".repeat(64),
    name: "stub.pdf",
    doc_type: "pay_stub",
    risk_score: 96,
    risk_band: "high",
    ml_probability: 0.9,
    verification: "fail",
    registry_used: true,
    coverage: 0.93,
    reasons: [
      { n: 1, check_id: "math.net_equation", category: "math", status: "fail",
        message: "Gross $1,811.25 minus deductions $414.93 = $1,396.32, but net pay shows $3,286.59", boxes: [[400, 300, 440, 310]] },
      { n: 2, check_id: "forensics.producer", category: "forensics", status: "warn",
        message: "Last written by a PDF editor (DocHub)", boxes: [] },
    ],
    checks: [
      { check_id: "math.net_equation", category: "math", status: "fail", message: "Net pay doesn't balance" },
      { check_id: "statutory.state_tax", category: "statutory", status: "pass", message: "No state tax in TX" },
    ],
    extracted: {
      employer: "Bluegate Staffing", ein: "83-9717592", employee: "Nadia F. Rivera", employee_id: "050429",
      work_state: "WA", pay_frequency: "biweekly", period_start: "2026-10-19", period_end: "2026-11-01",
      pay_date: "2026-11-06", earnings: [], deductions: {},
      gross: { label: "Gross", current: 1811.25, ytd: 40129.25 },
      total_deductions: { label: "Total", current: 414.93, ytd: 9294.43 },
      net: { label: "Net", current: 3286.59, ytd: 32725.09 },
      extraction_method: "text-layer",
    },
    page: { image: "/api/documents/x/page.png", width: 612, height: 792 },
    original: null,
    decision_allowed: true,
    ...overrides,
  } as DocResult;
}
