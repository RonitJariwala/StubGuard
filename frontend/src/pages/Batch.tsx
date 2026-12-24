import { useEffect, useState } from "react";
import CrossChecks from "../components/CrossChecks";
import Drawer from "../components/Drawer";
import Dropzone from "../components/Dropzone";
import { useDroppedFiles } from "../components/GlobalDrop";
import { IconDownload, IconLeft, IconPlus, IconRight } from "../components/Icons";
import QueueTable, { type Sort, type SortKey } from "../components/QueueTable";
import Workspace from "../components/Workspace";
import { useBatchQueue } from "../hooks/useBatchQueue";
import { BANDS, download, toCsv } from "../lib/format";
import { useKeys } from "../lib/keys";
import { useToast } from "../lib/toast";
import type { Band, Sample, Settings } from "../types";

type Filter = "all" | Band;

export default function Batch({ settings, samples, active }: { settings: Settings; samples: Sample[]; active: boolean }) {
  const notify = useToast();
  const { rows, cross, add, clear, recheck, pending, need, finished } = useBatchQueue(settings);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>({ key: "risk", dir: -1 });
  const [open, setOpen] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);

  const addSamples = () => add(samples.map((s) => ({ name: s.name, sample: s.name })));
  const shown = rows
    .filter((r) => filter === "all" || r.band === filter)
    .filter((r) => !query || r.name.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) =>
      sort.key === "name" ? sort.dir * a.name.localeCompare(b.name) : sort.dir * ((a.risk ?? 101) - (b.risk ?? 101)),
    );
  const count = (b: Band) => rows.filter((r) => r.band === b).length;
  const sortBy = (key: SortKey) => setSort((s) => ({ key, dir: s.key === key ? -s.dir : key === "risk" ? -1 : 1 }));

  // J/K move through the queue and Enter opens; the arrow keys switch documents while one is open.
  const openable = shown.filter((r) => r.doc);
  const at = openable.findIndex((r) => r.key === (open ?? cursor));
  const move = (d: number) => {
    if (!openable.length) return;
    const i = at < 0 ? (d > 0 ? 0 : openable.length - 1) : Math.min(openable.length - 1, Math.max(0, at + d));
    if (open) setOpen(openable[i].key);
    else {
      setCursor(openable[i].key);
      document.getElementById(`row-${openable[i].key}`)?.scrollIntoView({ block: "nearest" });
    }
  };
  useKeys(
    open
      ? { ArrowLeft: () => move(-1), ArrowRight: () => move(1) }
      : { j: () => move(1), k: () => move(-1), Enter: () => cursor && setOpen(cursor) },
    active,
  );
  useDroppedFiles((files) => add(files.map((f) => ({ name: f.name, file: f }))), active);
  useEffect(() => {
    window.addEventListener("stubguard:add-samples", addSamples);
    return () => window.removeEventListener("stubguard:add-samples", addSamples);
  });

  // Announce once the queue and the cross-document checks have both finished.
  useEffect(() => {
    if (finished && pending === 0 && rows.length) {
      notify(`Checked ${rows.length} documents. ${need} need a closer look.`, need ? "info" : "success");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished]);

  const exportCsv = () =>
    download(
      "stubguard-queue.csv",
      toCsv(rows.filter((r) => r.status === "done").map((r) => ({ ...r, band: r.band ? BANDS[r.band].label : undefined }))),
      "text/csv",
    );
  const closeDrawer = () => {
    setCursor(open);
    setOpen(null);
  };
  const openRow = rows.find((r) => r.key === open);
  const filters: [Filter, string][] = [
    ["all", `All ${rows.length}`],
    ["high", `High ${count("high")}`],
    ["review", `Review ${count("review")}`],
    ["low", `Low ${count("low")}`],
  ];

  return (
    <div>
      <div className="batch-head">
        <h1>Batch triage</h1>
        <p className="lede">
          Check a stack of documents and work through them highest risk first. Upload one person's pay stubs and bank
          statements together to compare them with each other.
        </p>
      </div>

      <Dropzone multiple compact onFiles={(files) => add(files.map((f) => ({ name: f.name, file: f })))}>
        <strong>Drop PDFs or photos here</strong>
        <span className="muted">or click to choose several files</span>
      </Dropzone>

      <div className="batch-tools">
        <button className="btn primary" onClick={addSamples}>
          <IconPlus /> Add all samples
        </button>
        {rows.length > 0 && (
          <>
            <button className="btn quiet" onClick={recheck} disabled={pending > 0}>Recheck with current settings</button>
            <button className="btn quiet" onClick={() => { clear(); setOpen(null); }}>Clear</button>
            <span className="spacer" />
            <div className="segmented" role="group" aria-label="Filter by result">
              {filters.map(([k, label]) => (
                <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}>{label}</button>
              ))}
            </div>
            <input className="search" type="search" placeholder="Find a document" aria-label="Find a document"
                   value={query} onChange={(e) => setQuery(e.target.value)} />
            <button className="btn" disabled={!rows.some((r) => r.status === "done")} onClick={exportCsv}>
              <IconDownload /> Export CSV
            </button>
          </>
        )}
      </div>

      {rows.length > 0 && (
        <>
          {pending > 0 && (
            <div className="progress" role="progressbar" aria-label="Checking documents"
                 aria-valuemin={0} aria-valuemax={rows.length} aria-valuenow={rows.length - pending}>
              <span style={{ width: `${((rows.length - pending) / rows.length) * 100}%` }} />
            </div>
          )}
          <p className="muted queue-summary" aria-live="polite">
            <strong>{need} of {rows.length}</strong> documents need a closer look.
            {pending > 0 && ` Still checking ${pending}.`} Select a row to open it, or use J and K.
          </p>
          <QueueTable rows={shown} cursor={cursor} sort={sort} onSort={sortBy} onOpen={setOpen} />
        </>
      )}

      <CrossChecks results={cross} />

      {openRow?.doc && (
        <Drawer onClose={closeDrawer}>
          {(close) => (
            <Workspace
              doc={openRow.doc!}
              onClose={close}
              closeLabel="Back to the queue"
              keysEnabled={active}
              top={
                <div className="drawer-nav">
                  <div className="segmented" role="group" aria-label="Move between documents">
                    <button disabled={at <= 0} onClick={() => move(-1)}><IconLeft width={15} height={15} /> Previous</button>
                    <button disabled={at >= openable.length - 1} onClick={() => move(1)}>Next <IconRight width={15} height={15} /></button>
                  </div>
                  <span className="num">Document {at + 1} of {openable.length}</span>
                  <span className="muted">Use ← and → to move through the queue</span>
                </div>
              }
            />
          )}
        </Drawer>
      )}
    </div>
  );
}
