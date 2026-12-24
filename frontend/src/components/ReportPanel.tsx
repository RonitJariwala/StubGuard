import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { saveDecision } from "../lib/api";
import { cssVars } from "../lib/css";
import { explain } from "../lib/explain";
import type { BankFields, Box, DocResult, Focus, LineItem, PayStubFields, Reason } from "../types";
import { useToast } from "../lib/toast";
import { BANDS, CATEGORY, STATUS, money } from "../lib/format";
import Evidence from "./Evidence";
import ScoreMeter from "./ScoreMeter";

interface ReasonProps {
  doc: DocResult;
  r: Reason;
  active: number | null;
  onHover: (n: number | null) => void;
  onPick: (n: number) => void;
  order: number;
}

function ReasonItem({ doc, r, active, onHover, onPick, order }: ReasonProps) {
  const original = r.check_id === "forensics.revision_diff" ? doc.original : null;
  const color = r.status === "fail" ? "var(--mark-fail)" : "var(--mark-warn)";
  return (
    <li id={`reason-${doc.id.slice(0, 8)}-${r.n}`} style={cssVars({ "--i": order })}
        className={`reason${r.status === "warn" ? " weak" : ""}${active === r.n ? " on" : ""}`}
        tabIndex={0} onMouseEnter={() => onHover(r.n)} onMouseLeave={() => onHover(null)}
        onClick={() => onPick(r.n)} onKeyDown={(e) => e.key === "Enter" && onPick(r.n)}>
      <span className={`badge ${r.status}`}>{r.n}</span>
      <div>
        <p>{r.message}</p>
        <p className="cat">{CATEGORY[r.category] || r.category}{r.status === "warn" ? ", weak on its own" : ""}</p>
        {explain(r) && (
          <details className="why" onClick={(e) => e.stopPropagation()}>
            <summary>Why this matters</summary>
            <p>{explain(r)}</p>
          </details>
        )}
        {r.boxes.length > 0 && (
          <div className="crops">
            {original ? (
              <>
                <Evidence page={original} boxes={original.changes.map((c) => c.box).filter((b): b is Box => !!b).slice(0, 1)}
                          color="var(--mark-orig)" caption="First saved" />
                <Evidence page={doc.page} boxes={r.boxes.slice(0, 1)} color={color} caption="As uploaded" />
              </>
            ) : (
              <Evidence page={doc.page} boxes={r.boxes} color={color} />
            )}
          </div>
        )}
      </div>
    </li>
  );
}

function Decision({ doc }: { doc: DocResult }) {
  const notify = useToast();
  const [state, setState] = useState<{ busy?: boolean; saved?: string; error?: string }>({});
  useEffect(() => setState({}), [doc.id]);
  const save = async (label: "altered" | "genuine") => {
    setState({ busy: true });
    try {
      await saveDecision(doc.id, label);
      setState({ saved: label });
      notify(`Marked ${doc.name} as ${label}`, "success");
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setState({ error: message });
      notify(message, "error");
    }
  };
  return (
    <section className="decision">
      <h3>Record the outcome</h3>
      <p>Once you've confirmed with the employer, mark what this document turned out to be. Only the check
        results are stored, never the document, and they're used the next time the model is retrained.</p>
      {state.saved ? (
        <div className="row">
          <span className="saved">Marked as {state.saved}</span>
          <button className="btn quiet small" onClick={() => setState({})}>Change</button>
        </div>
      ) : (
        <div className="row">
          <button className="btn" disabled={state.busy} onClick={() => save("altered")}>Mark as altered</button>
          <button className="btn" disabled={state.busy} onClick={() => save("genuine")}>Mark as genuine</button>
        </div>
      )}
      {state.error && <p className="error decision-error">{state.error}</p>}
    </section>
  );
}

function PayStubTable({ ex }: { ex: PayStubFields }) {
  const line = (l: LineItem) => [money(l.current), money(l.ytd)];
  return (
    <>
      <dl className="fields">
        <dt>Employee</dt><dd>{ex.employee || "-"}</dd>
        <dt>Employee ID</dt><dd>{ex.employee_id || "-"}</dd>
        <dt>Employer EIN</dt><dd>{ex.ein || "-"}</dd>
        <dt>Work state</dt><dd>{ex.work_state || "-"}</dd>
        <dt>Pay frequency</dt><dd>{ex.pay_frequency || "-"}</dd>
        <dt>Pay period</dt><dd>{ex.period_start} to {ex.period_end}</dd>
        <dt>Pay date</dt><dd>{ex.pay_date || "-"}</dd>
      </dl>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Line</th><th className="r">This period</th><th className="r">Year to date</th></tr></thead>
          <tbody>
            {ex.earnings.map((e, i) => <tr key={`e${i}`}><td>{e.label}{e.hours ? ` (${e.hours} h at ${money(e.rate)})` : ""}</td><td className="r">{money(e.current)}</td><td className="r">{money(e.ytd)}</td></tr>)}
            {ex.gross && <tr><td><strong>Gross pay</strong></td>{line(ex.gross).map((v, i) => <td key={i} className="r"><strong>{v}</strong></td>)}</tr>}
            {Object.values(ex.deductions).map((d, i) => <tr key={`d${i}`}><td>{d.label}</td><td className="r">{money(d.current)}</td><td className="r">{money(d.ytd)}</td></tr>)}
            {ex.total_deductions && <tr><td><strong>Total deductions</strong></td>{line(ex.total_deductions).map((v, i) => <td key={i} className="r"><strong>{v}</strong></td>)}</tr>}
            {ex.net && <tr><td><strong>Net pay</strong></td>{line(ex.net).map((v, i) => <td key={i} className="r"><strong>{v}</strong></td>)}</tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

function BankTable({ ex }: { ex: BankFields }) {
  return (
    <>
      <dl className="fields">
        <dt>Account holder</dt><dd>{ex.holder || "-"}</dd>
        <dt>Statement period</dt><dd>{ex.period_start} to {ex.period_end}</dd>
        <dt>Beginning balance</dt><dd>{money(ex.opening)}</dd>
        <dt>Total deposits</dt><dd>{money(ex.deposits)}</dd>
        <dt>Total withdrawals</dt><dd>{money(ex.withdrawals)}</dd>
        <dt>Ending balance</dt><dd>{money(ex.closing)}</dd>
      </dl>
      <div className="table-wrap txn-table">
        <table>
          <thead><tr><th>Date</th><th>Description</th><th className="r">Withdrawal</th><th className="r">Deposit</th><th className="r">Balance</th></tr></thead>
          <tbody>
            {ex.txns.map((t, i) => (
              <tr key={i}><td className="num">{t.day}</td><td>{t.desc}</td><td className="r">{t.withdrawal != null ? money(t.withdrawal) : ""}</td>
                <td className="r">{t.deposit != null ? money(t.deposit) : ""}</td><td className="r">{money(t.balance)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

const ORDER = { fail: 0, warn: 1, pass: 2, skip: 3 };

// Tab row with an underline that slides to the selected tab.
type Tab = "reasons" | "read" | "checks";

function Tabs({ tab, setTab, items }: { tab: Tab; setTab: (t: Tab) => void; items: [Tab, string][] }) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [bar, setBar] = useState({ left: 0, width: 0 });
  const labels = items.map((i) => i[1]).join("|"); // a count in a label changes the tab's width
  useLayoutEffect(() => {
    const el = refs.current[tab];
    if (el) setBar({ left: el.offsetLeft, width: el.offsetWidth });
  }, [tab, labels]);
  return (
    <div className="tabs" role="tablist">
      {items.map(([k, label]) => (
        <button key={k} ref={(el) => { refs.current[k] = el; }} role="tab" aria-selected={tab === k}
                onClick={() => setTab(k)}>{label}</button>
      ))}
      <span className="tab-bar" style={{ transform: `translateX(${bar.left}px)`, width: bar.width }} aria-hidden="true" />
    </div>
  );
}

interface Props {
  doc: DocResult;
  active: number | null;
  onHover: (n: number | null) => void;
  onPick: (n: number) => void;
  focus: Focus | null;
  onStep: (direction: number) => void;
}

export default function ReportPanel({ doc, active, onHover, onPick, focus, onStep }: Props) {
  const [tab, setTab] = useState<Tab>("reasons");
  useEffect(() => setTab("reasons"), [doc.id]);
  useEffect(() => {
    if (!focus) return;
    setTab("reasons");
    requestAnimationFrame(() => document.getElementById(`reason-${doc.id.slice(0, 8)}-${focus.n}`)
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- scroll only when a new focus request arrives
  }, [focus]);

  const band = BANDS[doc.risk_band];
  const strong = doc.reasons.filter((r) => r.status === "fail");
  const weak = doc.reasons.filter((r) => r.status === "warn");
  const counts = doc.checks.reduce<Record<string, number>>((a, c) => ({ ...a, [c.status]: (a[c.status] || 0) + 1 }), {});
  const item = (r: Reason, i: number) => <ReasonItem key={`${doc.id}-${r.n}`} doc={doc} r={r} active={active} onHover={onHover} onPick={onPick} order={i} />;

  return (
    <div className="report">
      <section className={`verdict band-${doc.risk_band}`} aria-live="polite">
        <h2>{band.title}</h2>
        <p>{band.advice}</p>
        <ScoreMeter score={doc.risk_score} />
      </section>

      {doc.doc_type === "pay_stub" && doc.registry_used && doc.verification === "pass" && (
        <p className="verify pass">Gross and net pay match the employer's payroll records.</p>
      )}
      {doc.doc_type === "pay_stub" && doc.registry_used && doc.verification === "skip" && (
        <p className="verify skip">This employer isn't covered by the payroll data source, so the figures couldn't be
          confirmed at the source.</p>
      )}

      <Tabs tab={tab} setTab={setTab} items={[["reasons", `Reasons (${doc.reasons.length})`], ["read", "What was read"],
                                              ["checks", `All checks (${doc.checks.length})`]]} />

      {tab === "reasons" && (
        <div className="tab-panel stack">
          {doc.reasons.length > 1 && (
            <div className="reason-head">
              <span className="note">
                {active ? `Showing reason ${active} of ${doc.reasons.length}` : "Step through the reasons"}
              </span>
              <span className="spacer" />
              <div className="segmented" role="group" aria-label="Step through reasons">
                <button onClick={() => onStep(-1)} title="Previous reason (K)">Previous</button>
                <button onClick={() => onStep(1)} title="Next reason (J)">Next</button>
              </div>
            </div>
          )}
          {strong.length > 0 && (
            <section className="reason-group">
              <h3>Strong evidence</h3>
              <ul className="reasons">{strong.map(item)}</ul>
            </section>
          )}
          {weak.length > 0 && (
            <section className="reason-group">
              <h3>Weak signals</h3>
              <p>Common in genuine documents too. They matter only alongside strong evidence.</p>
              <ul className="reasons">{weak.map((r, i) => item(r, i + strong.length))}</ul>
            </section>
          )}
          {!doc.reasons.length && (
            <p className="muted">Every check that could run passed. A low score isn't proof a document is genuine: a
              carefully made fake can pass every check.</p>
          )}
          {doc.decision_allowed && <Decision doc={doc} />}
        </div>
      )}

      {tab === "read" && (
        <div className="tab-panel stack tight">
          {doc.doc_type === "bank_statement" ? <BankTable ex={doc.extracted} /> : <PayStubTable ex={doc.extracted} />}
          <p className="note">
            Read from the {doc.extracted.extraction_method === "ocr" ? "photo with OCR" : "PDF's text layer"}.
            {doc.coverage != null && ` ${Math.round(doc.coverage * 100)}% of checks had the data they needed.`}
          </p>
        </div>
      )}

      {tab === "checks" && (
        <div className="tab-panel">
          <p className="note">
            {counts.pass || 0} passed, {counts.fail || 0} failed, {counts.warn || 0} weak signals,{" "}
            {counts.skip || 0} couldn't run for lack of data.
          </p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Result</th><th>Area</th><th>Detail</th></tr></thead>
              <tbody>
                {[...doc.checks].sort((a, b) => ORDER[a.status] - ORDER[b.status]).map((c, i) => (
                  <tr key={i}>
                    <td className={`status-${c.status} status-cell`}>{STATUS[c.status]}</td>
                    <td className="nowrap">{CATEGORY[c.category] || c.category}</td>
                    <td>{c.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
