import { useEffect, useRef, useState } from "react";
import { getInfo, getSamples } from "./lib/api";
import { useKeys } from "./lib/keys";
import { ToastProvider } from "./lib/toast";
import { ThemeProvider, useTheme } from "./theme/ThemeContext";
import CommandPalette from "./components/CommandPalette";
import GlobalDrop from "./components/GlobalDrop";
import Header from "./components/Header";
import { IconBook, IconDoc, IconKeyboard, IconPlus, IconQueue, IconSliders } from "./components/Icons";
import ShortcutsDialog from "./components/ShortcutsDialog";
import Batch from "./pages/Batch";
import HowItWorks from "./pages/HowItWorks";
import Review from "./pages/Review";

const ROUTES = ["", "batch", "how"];
const GITHUB = "https://github.com/RonitJariwala/StubGuard";

function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "");
  const [route, setRoute] = useState(read());
  useEffect(() => {
    const on = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return ROUTES.includes(route) ? route : "";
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
      <button className="hbtn icon" aria-expanded={open} aria-label="Settings" title="Settings" onClick={() => setOpen((o) => !o)}>
        <IconSliders />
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
  const [help, setHelp] = useState(false);
  const [search, setSearch] = useState(false);

  useEffect(() => {
    getSamples().then(setSamples).catch(() => setOffline(true));
    getInfo().then(setInfo).catch(() => setOffline(true));
  }, []);
  useEffect(() => { localStorage.setItem("stubguard-settings", JSON.stringify(settings)); }, [settings]);

  const flip = () => {
    const r = document.querySelector(".theme-toggle")?.getBoundingClientRect();
    theme.toggle(r && { x: r.left + r.width / 2, y: r.top + r.height / 2 });
  };
  const overlay = help || search;
  useKeys({ "?": () => setHelp(true), t: flip, "/": () => setSearch(true) }, !overlay);
  useEffect(() => {
    const on = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setSearch((s) => !s); }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const go = (r) => { window.location.hash = `#/${r}`; };
  const actions = [
    { group: "Go to", label: "Review a document", icon: IconDoc, run: () => go("") },
    { group: "Go to", label: "Batch triage", icon: IconQueue, run: () => go("batch") },
    { group: "Go to", label: "How it works", icon: IconBook, run: () => go("how") },
    { group: "Actions", label: "Check every sample in batch triage", icon: IconPlus,
      run: () => { go("batch"); setTimeout(() => window.dispatchEvent(new Event("stubguard:add-samples")), 50); } },
    { group: "Actions", label: theme.resolved === "dark" ? "Switch to the light theme" : "Switch to the dark theme",
      icon: IconSliders, run: flip },
    { group: "Actions", label: "Show keyboard shortcuts", icon: IconKeyboard, run: () => setHelp(true) },
  ];

  return (
    <>
      <a className="visually-hidden" href="#main">Skip to content</a>
      <Header route={route} info={info} offline={offline} settings={settings}
              onSearch={() => setSearch(true)} onHelp={() => setHelp(true)}
              settingsMenu={<Settings settings={settings} setSettings={setSettings} info={info} />} />

      <main className="main" id="main">
        {offline && (
          <p className="error" role="alert" style={{ marginBottom: "1.5rem" }}>
            Can't reach the StubGuard server. Start it with <code>python3 app.py</code> and reload this page.
          </p>
        )}
        <div className="route" hidden={route !== ""}>
          <Review settings={settings} samples={samples} active={route === "" && !overlay} />
        </div>
        <div className="route" hidden={route !== "batch"}>
          <Batch settings={settings} samples={samples} active={route === "batch" && !overlay} />
        </div>
        <div className="route" hidden={route !== "how"}><HowItWorks /></div>
      </main>

      <footer className="footer">
        <span>StubGuard supports human review. It is not an eligibility decision.</span>
        <span>All samples are synthetic.</span>
        <a href={GITHUB}>Source on GitHub</a>
      </footer>

      {route !== "how" && <GlobalDrop label={route === "batch" ? "Drop to add to the queue" : "Drop to check this document"} />}
      {help && <ShortcutsDialog onClose={() => setHelp(false)} />}
      {search && <CommandPalette samples={samples} actions={actions} onClose={() => setSearch(false)} />}
    </>
  );
}