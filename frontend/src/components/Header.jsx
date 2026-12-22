import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ThemeToggle } from "../theme/ThemeContext";
import { IconBook, IconClose, IconDoc, IconKeyboard, IconMenu, IconQueue, IconSearch } from "./Icons";

const NAV = [["", "Review", IconDoc], ["batch", "Batch triage", IconQueue], ["how", "How it works", IconBook]];

function Status({ info, offline, settings }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (!ref.current?.contains(e.target) || e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const state = offline ? "off" : info ? "on" : "wait";
  const rows = info ? [
    ["Rule checks and file forensics", true, "Always on"],
    ["Pattern model", info.model && settings.useMl, !info.model ? "Model file missing" : settings.useMl ? "On" : "Turned off in settings"],
    ["Employer payroll records", info.registry && settings.useRegistry, !info.registry ? "No data source" : settings.useRegistry ? "Demo data for the sample employers" : "Turned off in settings"],
    ["Reading photos (OCR)", info.ocr, info.ocr ? "Available" : "Tesseract isn't installed"],
  ] : [];
  return (
    <div className="status" ref={ref}>
      <button className="hbtn status-btn" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className={`dot ${state}`} aria-hidden="true" />
        <span className="status-label">{state === "off" ? "Server offline" : state === "on" ? "Ready" : "Connecting"}</span>
      </button>
      {open && (
        <div className="popover status-pop">
          {offline ? (
            <p>Can't reach the StubGuard server. Start it with <code>python3 app.py</code>, then reload.</p>
          ) : (
            <ul>
              {rows.map(([label, on, note]) => (
                <li key={label}><span className={`dot ${on ? "on" : "idle"}`} aria-hidden="true" />
                  <span><strong>{label}</strong><small>{note}</small></span></li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export default function Header({ route, info, offline, settings, onSearch, onHelp, settingsMenu }) {
  const [menu, setMenu] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [bar, setBar] = useState(null);
  const nav = useRef(null);

  useEffect(() => setMenu(false), [route]);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 4);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  // The indicator under the nav slides to the current page.
  useLayoutEffect(() => {
    const measure = () => {
      const el = nav.current?.querySelector('a[aria-current="page"]');
      setBar(el ? { left: el.offsetLeft, width: el.offsetWidth } : null);
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [route]);

  return (
    <header className={`header${scrolled ? " scrolled" : ""}`}>
      <button className="hbtn icon menu-btn" aria-label="Menu" aria-expanded={menu} onClick={() => setMenu((m) => !m)}>
        {menu ? <IconClose /> : <IconMenu />}
      </button>
      <a className="brand" href="#/">
        <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
          <rect x="5" y="2.5" width="22" height="27" rx="2.5" fill="#fff" />
          <path d="M9.5 9h13M9.5 13h9" stroke="#9fb4cb" strokeWidth="1.8" strokeLinecap="round" />
          <circle cx="20.5" cy="21" r="5.2" fill="none" stroke="#c8443a" strokeWidth="2" />
          <path d="m18.3 21 1.6 1.6 2.9-3.2" stroke="#c8443a" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="wordmark">StubGuard</span>
      </a>
      <nav className={`nav${menu ? " open" : ""}`} ref={nav} aria-label="Main">
        {NAV.map(([k, label, Icon]) => (
          <a key={k} href={`#/${k}`} aria-current={route === k ? "page" : undefined}><Icon /><span>{label}</span></a>
        ))}
        {bar && <span className="nav-bar" style={{ transform: `translateX(${bar.left}px)`, width: bar.width }} aria-hidden="true" />}
      </nav>
      <div className="header-tools">
        <button className="hbtn search-btn" onClick={onSearch} aria-label="Search pages, samples and actions">
          <IconSearch /><span className="search-label">Search</span><kbd>{navigator.platform.includes("Mac") ? "⌘K" : "Ctrl K"}</kbd>
        </button>
        <Status info={info} offline={offline} settings={settings} />
        <button className="hbtn icon shortcuts-btn" onClick={onHelp} aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)">
          <IconKeyboard />
        </button>
        <ThemeToggle />
        {settingsMenu}
      </div>
    </header>
  );
}