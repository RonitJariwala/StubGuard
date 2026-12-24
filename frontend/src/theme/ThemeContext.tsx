import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

const KEY = "stubguard-theme";
const ThemeContext = createContext<ThemeValue | null>(null);
const darkQuery = () => window.matchMedia("(prefers-color-scheme: dark)");
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export type Mode = "system" | "light" | "dark";
type Resolved = "light" | "dark";
interface ThemeValue {
  mode: Mode;
  resolved: Resolved;
  setMode: (next: Mode, origin?: { x: number; y: number }) => void;
  toggle: (origin?: { x: number; y: number }) => void;
}

const resolve = (mode: Mode): Resolved => (mode === "system" ? (darkQuery().matches ? "dark" : "light") : mode);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<Mode>(() => (localStorage.getItem(KEY) as Mode | null) || "system");
  const [resolved, setResolved] = useState<Resolved>(() => resolve(mode));

  useEffect(() => {
    const apply = () => setResolved(resolve(mode));
    apply();
    localStorage.setItem(KEY, mode);
    const q = darkQuery();
    q.addEventListener("change", apply);
    return () => q.removeEventListener("change", apply);
  }, [mode]);

  useEffect(() => {
    document.documentElement.dataset.theme = resolved;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "dark" ? "#1a2430" : "#ffffff");
  }, [resolved]);

  // Change the theme; with an origin point the new theme spreads out from there as a circle.
  const setMode = useCallback((next: Mode, origin?: { x: number; y: number }) => {
    if (!document.startViewTransition || reducedMotion() || resolve(next) === resolved) {
      setModeState(next);
      return;
    }
    const x = origin?.x ?? window.innerWidth / 2;
    const y = origin?.y ?? 0;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const t = document.startViewTransition(() => flushSync(() => {
      setModeState(next);
      setResolved(resolve(next));
    }));
    t.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 480, easing: "cubic-bezier(.3, 0, .2, 1)", pseudoElement: "::view-transition-new(root)" },
    )).catch(() => {});
  }, [resolved]);

  const toggle = useCallback((origin?: { x: number; y: number }) => setMode(resolved === "dark" ? "light" : "dark", origin), [resolved, setMode]);
  const value = useMemo(() => ({ mode, resolved, setMode, toggle }), [mode, resolved, setMode, toggle]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside <ThemeProvider>");
  return ctx;
}

export function ThemeToggle() {
  const { resolved, toggle } = useTheme();
  const dark = resolved === "dark";
  return (
    <button className="hbtn icon theme-toggle" data-dark={dark}
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"} title="Switch theme (T)"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              toggle({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
            }}>
      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <g className="sun">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </g>
        <path className="moon" d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    </button>
  );
}
