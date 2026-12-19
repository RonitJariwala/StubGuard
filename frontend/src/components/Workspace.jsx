import { useEffect, useState } from "react";
import { caseSummary, docKind, download, reportJson, stem } from "../lib/format";
import DocumentViewer from "./DocumentViewer";
import ReportPanel from "./ReportPanel";

export default function Workspace({ doc, onClose, closeLabel }) {
  const [hover, setHover] = useState(null);
  const [pinned, setPinned] = useState(null);
  const [viewerFocus, setViewerFocus] = useState(null);
  const [panelFocus, setPanelFocus] = useState(null);
  useEffect(() => { setHover(null); setPinned(null); }, [doc.id]);

  const pickFromPanel = (n) => {
    setPinned((p) => (p === n ? null : n));
    setViewerFocus({ n, t: Date.now() });
  };
  const pickFromViewer = (n) => {
    setPinned(n);
    setPanelFocus({ n, t: Date.now() });
  };

  return (
    <>
      <div className="doc-bar">
        <h1>{doc.name}</h1>
        <span className="tag">{docKind(doc)}</span>
        <span className="spacer" />
        <button className="btn" onClick={() => download(`${stem(doc.name)}-summary.md`, caseSummary(doc), "text/markdown")}>
          Download summary
        </button>
        <button className="btn" onClick={() => download(`${stem(doc.name)}-report.json`, reportJson(doc), "application/json")}>
          Download report
        </button>
        {onClose && <button className="btn primary" onClick={onClose}>{closeLabel}</button>}
      </div>
      <div className="workspace">
        <div className="viewer-wrap">
          <DocumentViewer doc={doc} active={hover ?? pinned} onHover={setHover} onPick={pickFromViewer} focus={viewerFocus} />
        </div>
        <ReportPanel doc={doc} active={hover ?? pinned} onHover={setHover} onPick={pickFromPanel} focus={panelFocus} />
      </div>
    </>
  );
}
