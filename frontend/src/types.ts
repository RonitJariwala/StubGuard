// Shapes returned by the StubGuard API (see app.py and stubguard/service.py).

export type Status = "fail" | "warn" | "pass" | "skip";
export type Band = "low" | "review" | "high";
export type Box = [number, number, number, number];

export interface Reason {
  n: number;
  check_id: string;
  category: string;
  status: Status;
  message: string;
  boxes: Box[];
}

export interface Check {
  check_id: string;
  category: string;
  status: Status;
  message: string;
}

export interface Page {
  image: string;
  width: number;
  height: number;
}

export interface Change {
  before: string | null;
  after: string | null;
  box?: Box | null;
}

export interface Original extends Page {
  changes: Change[];
}

export interface LineItem {
  label: string;
  current: number | null;
  ytd: number | null;
  rate?: number | null;
  hours?: number | null;
}

export interface PayStubFields {
  employer: string | null;
  ein: string | null;
  employee: string | null;
  employee_id: string | null;
  work_state: string | null;
  pay_frequency: string | null;
  period_start: string | null;
  period_end: string | null;
  pay_date: string | null;
  earnings: LineItem[];
  deductions: Record<string, LineItem>;
  gross: LineItem | null;
  total_deductions: LineItem | null;
  net: LineItem | null;
  extraction_method: string;
}

export interface Txn {
  day: string | null;
  desc: string;
  withdrawal: number | null;
  deposit: number | null;
  balance: number | null;
}

export interface BankFields {
  bank: string | null;
  holder: string | null;
  period_start: string | null;
  period_end: string | null;
  opening: number | null;
  deposits: number | null;
  withdrawals: number | null;
  closing: number | null;
  txns: Txn[];
  extraction_method: string;
}

interface DocBase {
  id: string;
  name: string;
  risk_score: number;
  risk_band: Band;
  ml_probability: number | null;
  verification: "pass" | "fail" | "skip" | null;
  registry_used: boolean;
  coverage: number | null;
  reasons: Reason[];
  checks: Check[];
  page: Page;
  original: Original | null;
  decision_allowed: boolean;
}

export type DocResult =
  | (DocBase & { doc_type: "pay_stub"; extracted: PayStubFields })
  | (DocBase & { doc_type: "bank_statement"; extracted: BankFields });

export interface Sample {
  name: string;
  group: "genuine" | "altered" | "case";
  title: string;
  description: string;
  kind: string;
}

export interface Info {
  model: boolean;
  registry: boolean;
  ocr: boolean;
}

export interface CrossResult {
  check: string;
  status: "pass" | "fail";
  message: string;
  involved: string[];
  documents: string[];
  severity: "high" | "review" | null;
}

export interface Settings {
  useMl: boolean;
  useRegistry: boolean;
}

export interface Spot {
  box: Box;
  ns: number[];
  status: Status | "orig";
}

// A moment to scroll something into view; the timestamp makes repeated requests distinct.
export interface Focus {
  n: number;
  t: number;
}
