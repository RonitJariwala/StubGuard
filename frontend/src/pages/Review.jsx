import { useEffect, useRef, useState } from "react";
import { analyzeFile, analyzeSample } from "../lib/api";
import Dropzone from "../components/Dropzone";
import SampleList from "../components/SampleList";
import Workspace from "../components/Workspace";

export default function Review({ settings, samples }) {
  const [doc, setDoc] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const source = useRef(null);

  const run = async (src, quiet = false) => {
    source.current = src;
    if (!quiet) setBusy(src.name);
    setError(null);
    try {
      const d = src.file ? await analyzeFile(src.file, settings) : await analyzeSample(src.sample, settings);
      setDoc(d);
      if (!quiet) window.scrollTo(0, 0);
    } catch (e) {
      setError(e.message);
      if (!quiet) setDoc(null);
    } finally {
      setBusy(null);
    }
  };

  // Changing a setting re-checks the open document so the effect is visible.
  useEffect(() => { if (doc && source.current) run(source.current, true); }, [settings]);

  if (busy) {
    return (
      <div className="start" aria-busy="true">
        <p><span className="spinner" /> Checking <strong>{busy}</strong></p>
      </div>
    );
  }
  if (doc) {
    return <Workspace doc={doc} onClose={() => { setDoc(null); source.current = null; }} closeLabel="Check another document" />;
  }
  return (
    <div className="start">
      <header>
        <h1>Check an income document</h1>
        <p className="lede">Upload a pay stub or bank statement. StubGuard checks the numbers, looks for signs of
          editing, and shows where each problem is on the page.</p>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <Dropzone onFiles={([f]) => run({ name: f.name, file: f })}>
        <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="var(--civic)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /><path d="M12 17v-6M9.5 13.5 12 11l2.5 2.5" />
        </svg>
        <strong>Drop a PDF or photo here</strong>
        <span className="muted">or click to choose a file. PDF, PNG or JPG, up to 20 MB.</span>
      </Dropzone>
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
