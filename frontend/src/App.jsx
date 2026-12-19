import { useEffect, useRef, useState } from "react";
import { getInfo, getSamples } from "./lib/api";
import Batch from "./pages/Batch";
import HowItWorks from "./pages/HowItWorks";
import Review from "./pages/Review";

const PAGES = [["", "Review"], ["batch", "Batch triage"], ["how", "How it works"]];
const GITHUB = "https://github.com/RonitJariwala/StubGuard";

function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "");
  const [route, setRoute] = useState(read());
  useEffect(() => {
    const on = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return PAGES.some(([k]) => k === route) ? route : "";
}

function loadSettings() {
  try { return { useMl: true, useRegistry: true, ...JSON.parse(localStorage.getItem("stubguard-settings")) }; }
  catch { return { useMl: true, useRegistry: true }; }
}

function Settings({ settings, setSettings, info }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (!ref.current?.contains(e.target) || e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const toggle = (k) => (e) => setSettings((s) => ({ ...s, [k]: e.target.checked }));
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button className="btn quiet" aria-expanded={open} aria-label="Settings" onClick={() => setOpen((o) => !o)}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" />
        </svg>
        <span className="settings-label">Settings</span>
      </button>
      {open && (
        <div className="popover">
          <label className="switch">
            <input type="checkbox" checked={settings.useMl} onChange={toggle("useMl")} disabled={info && !info.model} />
            <span className="track" />
            <span>Pattern model<small>Blend a model trained on known forgeries with the rule checks.</small></span>
          </label>
          <label className="switch">
            <input type="checkbox" checked={settings.useRegistry} onChange={toggle("useRegistry")} disabled={info && !info.registry} />
            <span className="track" />
            <span>Employer payroll records<small>Compare pay stubs with a demo payroll data source for the sample employers.</small></span>
          </label>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const route = useRoute();
  const [settings, setSettings] = useState(loadSettings);
  const [samples, setSamples] = useState([]);
  const [info, setInfo] = useState(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    getSamples().then(setSamples).catch(() => setOffline(true));
    getInfo().then(setInfo).catch(() => {});
  }, []);
  useEffect(() => { localStorage.setItem("stubguard-settings", JSON.stringify(settings)); }, [settings]);

  return (
    <>
      <header className="header">
        <a className="brand" href="#/">
          <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
            <rect x="6" y="3" width="20" height="26" rx="2" fill="var(--civic)" />
            <path d="M11 17l4 4 7-9" stroke="white" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>StubGuard</span>
        </a>
        <nav className="nav">
          {PAGES.map(([k, label]) => (
            <a key={k} href={`#/${k}`} aria-current={route === k ? "page" : undefined}>{label}</a>
          ))}
        </nav>
        <Settings settings={settings} setSettings={setSettings} info={info} />
      </header>

      <main className="main">
        {offline && (
          <p className="error" role="alert" style={{ marginBottom: "1.5rem" }}>
            Can't reach the StubGuard server. Start it with <code>python app.py</code> and reload this page.
          </p>
        )}
        <div hidden={route !== ""}><Review settings={settings} samples={samples} /></div>
        <div hidden={route !== "batch"}><Batch settings={settings} samples={samples} /></div>
        <div hidden={route !== "how"}><HowItWorks /></div>
      </main>

      <footer className="footer">
        <span>StubGuard supports human review. It is not an eligibility decision.</span>
        <span>All samples are synthetic.</span>
        <a href={GITHUB}>Source on GitHub</a>
      </footer>
    </>
  );
}
