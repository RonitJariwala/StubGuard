import { useEffect, useRef, useState } from "react";
import { getInfo, getSamples } from "./lib/api";
import { useKeys } from "./lib/keys";
import { ToastProvider } from "./lib/toast";
import { ThemeProvider, ThemeToggle, useTheme } from "./theme/ThemeContext";
import GlobalDrop from "./components/GlobalDrop";
import ShortcutsDialog from "./components/ShortcutsDialog";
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
  const theme = useTheme();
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
          <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" />
        </svg>
        <span className="settings-label">Settings</span>
      </button>
      {open && (
        <div className="popover">
          <div>
            <p className="label">Appearance</p>
            <div className="segmented" role="group" aria-label="Appearance">
              {[["system", "Match system"], ["light", "Light"], ["dark", "Dark"]].map(([k, label]) => (
                <button key={k} aria-pressed={theme.mode === k} onClick={() => theme.setMode(k)}>{label}</button>
              ))}
            </div>
          </div>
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
  return (
    <ThemeProvider>
      <ToastProvider>
        <Shell />
      </ToastProvider>
    </ThemeProvider>
  );
}

function Shell() {
  const route = useRoute();
  const theme = useTheme();
  const [settings, setSettings] = useState(loadSettings);
  const [samples, setSamples] = useState([]);
  const [info, setInfo] = useState(null);
  const [offline, setOffline] = useState(false);
  const [menu, setMenu] = useState(false);
  const [help, setHelp] = useState(false);

  useEffect(() => {
    getSamples().then(setSamples).catch(() => setOffline(true));
    getInfo().then(setInfo).catch(() => {});
  }, []);
  useEffect(() => { localStorage.setItem("stubguard-settings", JSON.stringify(settings)); }, [settings]);
  useEffect(() => setMenu(false), [route]);

  const flip = () => {
    const r = document.querySelector(".theme-toggle")?.getBoundingClientRect();
    theme.toggle(r && { x: r.left + r.width / 2, y: r.top + r.height / 2 });
  };
  useKeys({ "?": () => setHelp(true), t: flip }, !help);

  return (
    <>
      <a className="visually-hidden" href="#main">Skip to content</a>
      <header className="header">
        <button className="btn quiet icon menu-btn" aria-label="Menu" aria-expanded={menu} onClick={() => setMenu((m) => !m)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            {menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
          </svg>
        </button>
        <a className="brand" href="#/">
          <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
            <rect x="6" y="3" width="20" height="26" rx="2" fill="var(--civic)" />
            <path d="M11 17l4 4 7-9" stroke="var(--surface)" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>StubGuard</span>
        </a>
        <nav className={`nav${menu ? " open" : ""}`}>
          {PAGES.map(([k, label]) => (
            <a key={k} href={`#/${k}`} aria-current={route === k ? "page" : undefined}>{label}</a>
          ))}
        </nav>
        <div className="header-tools">
          <button className="btn quiet icon shortcuts-btn" onClick={() => setHelp(true)} aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <rect x="2" y="6" width="20" height="12" rx="2" /><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10" />
            </svg>
          </button>
          <ThemeToggle />
          <Settings settings={settings} setSettings={setSettings} info={info} />
        </div>
      </header>

      <main className="main" id="main">
        {offline && (
          <p className="error" role="alert" style={{ marginBottom: "1.5rem" }}>
            Can't reach the StubGuard server. Start it with <code>python app.py</code> and reload this page.
          </p>
        )}
        <div className="route" hidden={route !== ""}><Review settings={settings} samples={samples} active={route === "" && !help} /></div>
        <div className="route" hidden={route !== "batch"}><Batch settings={settings} samples={samples} active={route === "batch" && !help} /></div>
        <div className="route" hidden={route !== "how"}><HowItWorks /></div>
      </main>

      <footer className="footer">
        <span>StubGuard supports human review. It is not an eligibility decision.</span>
        <span>All samples are synthetic.</span>
        <a href={GITHUB}>Source on GitHub</a>
      </footer>

      {route !== "how" && <GlobalDrop label={route === "batch" ? "Drop to add to the queue" : "Drop to check this document"} />}
      {help && <ShortcutsDialog onClose={() => setHelp(false)} />}
    </>
  );
}