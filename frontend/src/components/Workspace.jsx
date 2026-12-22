import { useEffect, useState } from "react";
import { useKeys } from "../lib/keys";
import { caseSummary, docKind, download, reportJson, stem } from "../lib/format";
import { useToast } from "../lib/toast";
import DocumentViewer, { ZOOMS } from "./DocumentViewer";
import { IconDownload } from "./Icons";
import ReportPanel from "./ReportPanel";

const narrow = () => window.matchMedia("(max-width: 1020px)").matches;

export default function Workspace({ doc, onClose, closeLabel, keysEnabled = true, top = null }) {
  const notify = useToast();
  const [hover, setHover] = useState(null);
  const [pinned, setPinned] = useState(null);
  const [viewerFocus, setViewerFocus] = useState(null);
  const [panelFocus, setPanelFocus] = useState(null);
  const [view, setView] = useState("uploaded");
  const [zoom, setZoom] = useState(1);
  const [marksOn, setMarksOn] = useState(true);
  const [pane, setPane] = useState("document");
  useEffect(() => { setHover(null); setPinned(null); setView("uploaded"); setZoom(1); }, [doc.id]);

  const show = (n) => {
    setPinned(n);
    setViewerFocus({ n, t: Date.now() });
    setPanelFocus({ n, t: Date.now() });
  };
  const pickFromPanel = (n) => {
    if (narrow()) setPane("document");
    setPinned((p) => (p === n && !narrow() ? null : n));
    setViewerFocus({ n, t: Date.now() });
  };
  const pickFromViewer = (n) => {
    if (narrow()) setPane("findings");
    setPinned(n);
    setPanelFocus({ n, t: Date.now() });
  };
  const count = doc.reasons.length;
  const step = (d) => count && show(pinned == null ? (d > 0 ? 1 : count) : Math.min(count, Math.max(1, pinned + d)));
  const zi = ZOOMS.indexOf(zoom);

  useKeys({
    j: () => step(1), ArrowDown: () => step(1),
    k: () => step(-1), ArrowUp: () => step(-1),
    m: () => setMarksOn((v) => !v),
    c: () => doc.original && setView((v) => (v === "compare" ? "uploaded" : "compare")),
    "+": () => setZoom(ZOOMS[Math.min(ZOOMS.length - 1, zi + 1)]),
    "=": () => setZoom(ZOOMS[Math.min(ZOOMS.length - 1, zi + 1)]),
    "-": () => setZoom(ZOOMS[Math.max(0, zi - 1)]),
    0: () => setZoom(1),
    ...(pinned != null ? { Escape: () => setPinned(null) } : {}),
  }, keysEnabled);

  const save = (kind) => {
    if (kind === "summary") download(`${stem(doc.name)}-summary.md`, caseSummary(doc), "text/markdown");
    else download(`${stem(doc.name)}-report.json`, reportJson(doc), "application/json");
    notify(kind === "summary" ? "Case summary downloaded" : "Full report downloaded", "success");
  };

  return (
    <>
      {top}
      <div className="doc-bar">
        <h1>{doc.name}</h1>
        <span className="tag">{docKind(doc)}</span>
        <span className="spacer" />
        <button className="btn" onClick={() => save("summary")}><IconDownload /> Download summary</button>
        <button className="btn" onClick={() => save("json")}><IconDownload /> Download report</button>
        {onClose && <button className="btn primary" onClick={onClose}>{closeLabel}</button>}
      </div>
      <div className="segmented pane-switch" role="group" aria-label="Show">
        <button aria-pressed={pane === "document"} onClick={() => setPane("document")}>Document</button>
        <button aria-pressed={pane === "findings"} onClick={() => setPane("findings")}>Findings ({count})</button>
      </div>
      <div className="workspace" data-pane={pane}>
        <div className="viewer-wrap">
          <DocumentViewer doc={doc} active={hover ?? pinned} onHover={setHover} onPick={pickFromViewer} focus={viewerFocus}
                          view={view} setView={setView} zoom={zoom} setZoom={setZoom} marksOn={marksOn} setMarksOn={setMarksOn} />
        </div>
        <ReportPanel doc={doc} active={hover ?? pinned} onHover={setHover} onPick={pickFromPanel} focus={panelFocus}
                     onStep={step} />
      </div>
    </>
  );
}