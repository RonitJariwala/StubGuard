import { useEffect, useMemo, useRef, useState } from "react";
import { analyzeFile, analyzeSample, crosscheck } from "../lib/api";
import { BANDS, docKind, download, toCsv } from "../lib/format";
import Dropzone from "../components/Dropzone";
import Workspace from "../components/Workspace";

let counter = 0;

function Drawer({ onClose, children }) {
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", esc);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", esc); document.body.style.overflow = ""; };
  }, [onClose]);
  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} />
      <div className="drawer" role="dialog" aria-modal="true">{children}</div>
    </>
  );
}

export default function Batch({ settings, samples }) {
  const [items, setItems] = useState([]);
  const [cross, setCross] = useState([]);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState({ key: "risk", dir: -1 });
  const [open, setOpen] = useState(null);
  const queue = useRef(Promise.resolve());
  const docs = useRef({});

  const update = (key, patch) => setItems((all) => all.map((it) => (it.key === key ? { ...it, ...patch } : it)));

  const refreshCross = async () => {
    const ids = Object.values(docs.current).map((d) => d.id);
    try { setCross(ids.length > 1 ? await crosscheck(ids) : []); } catch { setCross([]); }
  };

  const add = (sources) => {
    const fresh = sources.map((s) => ({ key: `k${++counter}`, name: s.name, source: s, status: "queued" }));
    setItems((all) => [...all, ...fresh]);
    for (const it of fresh) {
      queue.current = queue.current.then(async () => {
        update(it.key, { status: "checking" });
        try {
          const s = it.source;
          const doc = s.file ? await analyzeFile(s.file, settings) : await analyzeSample(s.sample, settings);
          docs.current[it.key] = doc;
          update(it.key, { status: "done", doc });
        } catch (e) {
          update(it.key, { status: "error", error: e.message });
        }
      });
    }
    queue.current = queue.current.then(refreshCross);
  };

  const clear = () => { setItems([]); setCross([]); docs.current = {}; setOpen(null); };
  const recheck = () => { const sources = items.map((it) => it.source); clear(); add(sources); };

  // Documents the server blamed for a disagreement, with how strongly.
  const blamed = useMemo(() => {
    const m = {};
    for (const c of cross) {
      for (const name of c.documents || []) {
        if (!m[name] || c.severity === "high") m[name] = { message: c.message, severity: c.severity };
      }
    }
    return m;
  }, [cross]);

  // A cross-document problem becomes reason 1, in the queue and in the detail view.
  const withCross = (d) => {
    const hit = d && blamed[d.name];
    if (!hit) return d;
    const high = hit.severity === "high" || d.risk_band === "high";
    const first = { n: 1, check_id: "crosscheck", category: "crossdoc", status: "fail", message: hit.message, boxes: [] };
    return { ...d, risk_score: Math.max(d.risk_score, hit.severity === "high" ? 90 : 50),
             risk_band: high ? "high" : "review",
             reasons: [first, ...d.reasons.map((r) => ({ ...r, n: r.n + 1 }))] };
  };

  const rows = useMemo(() => items.map((it) => {
    const d = withCross(it.doc);
    return { ...it, doc: d, risk: d?.risk_score ?? null, band: d?.risk_band ?? null,
             reason: it.error || d?.reasons[0]?.message || (d ? "No problems found" : ""),
             kind: d ? docKind(d) : "" };
  }), [items, blamed]);

  const shown = rows
    .filter((r) => filter === "all" || r.band === filter)
    .filter((r) => !query || r.name.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) => sort.key === "name"
      ? sort.dir * a.name.localeCompare(b.name)
      : sort.dir * ((a.risk ?? 101) - (b.risk ?? 101)));

  const done = rows.filter((r) => r.status === "done");
  const pending = rows.filter((r) => r.status === "queued" || r.status === "checking").length;
  const need = rows.filter((r) => r.band === "high" || r.band === "review" || r.status === "error").length;
  const count = (b) => rows.filter((r) => r.band === b).length;
  const openRow = rows.find((r) => r.key === open);
  const sortBy = (key) => setSort((s) => ({ key, dir: s.key === key ? -s.dir : key === "risk" ? -1 : 1 }));
  const arrow = (key) => (sort.key === key ? (sort.dir < 0 ? " ▼" : " ▲") : "");

  return (
    <div>
      <div className="batch-head">
        <div>
          <h1>Batch triage</h1>
          <p className="lede">Check a stack of documents and work through them highest risk first. Upload one
            person's pay stubs and bank statements together to match each paycheck to a deposit.</p>
        </div>
      </div>

      <Dropzone multiple compact onFiles={(files) => add(files.map((f) => ({ name: f.name, file: f })))}>
        <strong>Drop PDFs or photos here</strong>
        <span className="muted">or click to choose several files</span>
      </Dropzone>

      <div className="batch-tools">
        <button className="btn" onClick={() => add(samples.map((s) => ({ name: s.name, sample: s.name })))}>
          Add all samples
        </button>
        {items.length > 0 && (
          <>
            <button className="btn quiet" onClick={recheck} disabled={pending > 0}>Recheck with current settings</button>
            <button className="btn quiet" onClick={clear}>Clear</button>
          </>
        )}
        <span className="spacer" />
        {items.length > 0 && (
          <>
            <div className="segmented" role="group" aria-label="Filter by result">
              {[["all", `All ${rows.length}`], ["high", `High ${count("high")}`], ["review", `Review ${count("review")}`], ["low", `Low ${count("low")}`]].map(([k, label]) => (
                <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}>{label}</button>
              ))}
            </div>
            <input className="search" type="search" placeholder="Find a document" aria-label="Find a document"
                   value={query} onChange={(e) => setQuery(e.target.value)} />
            <button className="btn" disabled={!done.length}
                    onClick={() => download("stubguard-queue.csv", toCsv(rows.filter((r) => r.status === "done")
                      .map((r) => ({ ...r, band: BANDS[r.band]?.label }))), "text/csv")}>
              Export CSV
            </button>
          </>
        )}
      </div>

      {items.length > 0 && (
        <>
          <p className="muted" style={{ marginBottom: ".6rem" }} aria-live="polite">
            <strong style={{ color: "var(--ink)" }}>{need} of {rows.length}</strong> documents need a closer look.
            {pending > 0 && ` Still checking ${pending}.`} Select a row to open it.
          </p>
          <div className="table-wrap">
            <table className="queue">
              <thead>
                <tr>
                  <th><button className="btn quiet small" onClick={() => sortBy("name")}>Document{arrow("name")}</button></th>
                  <th>Type</th>
                  <th><button className="btn quiet small" onClick={() => sortBy("risk")}>Risk{arrow("risk")}</button></th>
                  <th>Result</th>
                  <th>Main reason</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.key} className={r.band ? `band-${r.band}` : ""} tabIndex={r.doc ? 0 : -1}
                      onClick={() => r.doc && setOpen(r.key)}
                      onKeyDown={(e) => e.key === "Enter" && r.doc && setOpen(r.key)}>
                    <td style={{ fontWeight: 600 }}>{r.name.replace(/_/g, "_\u200b")}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{r.kind}</td>
                    <td>
                      {r.status === "checking" ? <span className="muted"><span className="spinner" /> Checking</span>
                        : r.status === "queued" ? <span className="muted">Waiting</span>
                        : r.risk != null && (
                          <span className="mini-meter num"><span className="bar"><span style={{ width: `${r.risk}%` }} /></span>{r.risk}</span>
                        )}
                    </td>
                    <td>{r.status === "error" ? <span className="status-fail">Unreadable</span>
                      : r.band && <span className="band-text">{BANDS[r.band].label}</span>}</td>
                    <td style={{ minWidth: 240 }}>{r.reason}</td>
                  </tr>
                ))}
                {!shown.length && <tr><td colSpan={5} className="muted">No documents match this filter.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}

      {cross.length > 0 && (
        <section className="cross">
          <h2>Across documents</h2>
          <p className="muted" style={{ maxWidth: "70ch" }}>A person's documents have to agree with each other. Each
            paycheck should appear as a deposit on their bank statement, and each pay stub's year-to-date totals should
            equal the previous stub's totals plus this period's pay. These catch edits that look consistent on their
            own. When one document is confirmed by employer records, the other is the one flagged; otherwise both
            go to review.</p>
          <ul>
            {cross.map((c, i) => (
              <li key={i}>
                <span className={`badge ${c.status !== "fail" ? "pass" : c.severity === "high" ? "fail" : "warn"}`}
                      aria-label={c.status === "fail" ? "Problem" : "Matched"}>
                  {c.status === "fail" ? "!" : "✓"}
                </span>
                <p>{c.message}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {openRow?.doc && (
        <Drawer onClose={() => setOpen(null)}>
          <Workspace doc={openRow.doc} onClose={() => setOpen(null)} closeLabel="Back to the queue" />
        </Drawer>
      )}
    </div>
  );
}
