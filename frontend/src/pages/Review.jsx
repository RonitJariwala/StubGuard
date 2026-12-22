import { useEffect, useRef, useState } from "react";
import { analyzeFile, analyzeSample } from "../lib/api";
import { useToast } from "../lib/toast";
import { Marks } from "../components/DocumentViewer";
import Dropzone from "../components/Dropzone";
import { IconUpload } from "../components/Icons";
import { groupMarks } from "../lib/marks";
import { useDroppedFiles } from "../components/GlobalDrop";
import SampleList from "../components/SampleList";
import Workspace from "../components/Workspace";

function Recent({ items, current, onOpen }) {
  if (!items.length) return null;
  return (
    <div className="recent" role="group" aria-label="Recently checked">
      <span>Recently checked</span>
      {items.map((r) => (
        <button key={r.doc.id} className={`chip band-${r.doc.risk_band}`} aria-current={r.doc.id === current}
                onClick={() => onOpen(r)} title={`${r.doc.name}, risk ${r.doc.risk_score}`}>
          <span className="dot" aria-hidden="true" />
          <span className="name">{r.doc.name}</span>
        </button>
      ))}
    </div>
  );
}

const EXAMPLE = "forged_net_pay_covered_and_retyped.pdf";

// A real flagged sample, with its marks drawing on, so the page shows what it does before you read anything.
function Example({ doc, onOpen }) {
  if (!doc) return <div className="example"><div className="skeleton example-skeleton" /></div>;
  const change = doc.original?.changes?.find((c) => c.before && c.after);
  return (
    <figure className="example">
      <button className="example-paper" onClick={onOpen} aria-label="Open this example">
        <span className="example-page">
          <img src={doc.page.image} alt="A sample pay stub with its problems marked" draggable={false} />
          <Marks page={doc.page} spots={groupMarks(doc.reasons)} />
        </span>
      </button>
      <figcaption>
        <strong>Example: a retyped pay stub</strong>
        <span>{change
          ? `It shows net pay of $${change.after}, but an earlier version saved inside the file says $${change.before}.`
          : doc.reasons[0]?.message}</span>
        <button className="link-btn" onClick={onOpen}>Open this example</button>
      </figcaption>
    </figure>
  );
}

export default function Review({ settings, samples, active }) {
  const [example, setExample] = useState(null);
  const notify = useToast();
  const [doc, setDoc] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [recent, setRecent] = useState([]);
  const source = useRef(null);

  const remember = (src, d) => setRecent((all) => [{ src, doc: d }, ...all.filter((r) => r.doc.id !== d.id)].slice(0, 6));

  const run = async (src, quiet = false) => {
    source.current = src;
    if (!quiet) setBusy(src.name);
    setError(null);
    try {
      const d = src.file ? await analyzeFile(src.file, settings) : await analyzeSample(src.sample, settings);
      setDoc(d);
      remember(src, d);
      if (quiet) notify("Checked again with your new settings");
      else window.scrollTo(0, 0);
    } catch (e) {
      setError(e.message);
      notify(e.message, "error");
      if (!quiet) setDoc(null);
    } finally {
      setBusy(null);
    }
  };

  // Changing a setting re-checks the open document so the effect is visible.
  useEffect(() => { if (doc && source.current) run(source.current, true); }, [settings]);
  useDroppedFiles(([f]) => run({ name: f.name, file: f }), active);

  useEffect(() => {
    if (example || !samples.some((s) => s.name === EXAMPLE)) return;
    analyzeSample(EXAMPLE, settings).then(setExample).catch(() => {});
  }, [samples]);

  // The search palette can open any sample from anywhere.
  useEffect(() => {
    const on = (e) => {
      if (window.location.hash.replace(/^#\/?/, "") !== "") window.location.hash = "#/";
      run({ name: e.detail, sample: e.detail });
    };
    window.addEventListener("stubguard:open-sample", on);
    return () => window.removeEventListener("stubguard:open-sample", on);
  });

  const open = (r) => { source.current = r.src; setDoc(r.doc); window.scrollTo(0, 0); };
  const close = () => { setDoc(null); source.current = null; };

  if (busy) {
    return (
      <div className="loading" aria-busy="true">
        <p><span className="spinner" /> Checking <strong>{busy}</strong></p>
        <div className="workspace">
          <div className="skeleton" style={{ height: "62vh" }} />
          <div style={{ display: "grid", gap: "1rem", alignContent: "start" }}>
            <div className="skeleton" style={{ height: "7rem" }} />
            <div className="skeleton" style={{ height: "3rem" }} />
            <div className="skeleton" style={{ height: "10rem" }} />
          </div>
        </div>
      </div>
    );
  }
  if (doc) {
    return (
      <Workspace doc={doc} onClose={close} closeLabel="Check another document" keysEnabled={active}
                 top={recent.length > 1 && <div style={{ marginBottom: "1rem" }}><Recent items={recent} current={doc.id} onOpen={open} /></div>} />
    );
  }
  return (
    <div className="start">
      <section className="hero">
        <div className="hero-text">
          <h1>Check an income document before you rely on it</h1>
          <p className="lede">Upload a pay stub or bank statement. StubGuard checks every figure against payroll and
            tax rules, looks for signs the file was edited, and marks each problem on the page.</p>
          {error && <p className="error" role="alert">{error}</p>}
          <Dropzone onFiles={([f]) => run({ name: f.name, file: f })}>
            <IconUpload width={34} height={34} style={{ color: "var(--civic)" }} />
            <strong>Drop a PDF or photo here</strong>
            <span className="muted">or click to choose a file. PDF, PNG or JPG, up to 20 MB.</span>
          </Dropzone>
          <Recent items={recent} onOpen={open} />
        </div>
        <Example doc={example} onOpen={() => { source.current = { name: EXAMPLE, sample: EXAMPLE }; setDoc(example); remember(source.current, example); }} />
      </section>
      <section>
        <h2 style={{ marginBottom: "1rem" }}>Or open a sample</h2>
        <SampleList samples={samples} onPick={(s) => run({ name: s.name, sample: s.name })} />
        <p className="muted" style={{ marginTop: "1.25rem", fontSize: ".9rem" }}>
          All samples are synthetic, with fictional employers and people.
        </p>
      </section>
    </div>
  );
}