import { useEffect, useRef } from "react";

const GROUPS: [string, [string[], string][]][] = [
  ["Reviewing a document", [
    [["J", "↓"], "Next reason"], [["K", "↑"], "Previous reason"], [["M"], "Show or hide marks"],
    [["C"], "Compare with the first saved version"], [["+", "−"], "Zoom in or out"], [["0"], "Fit to width"],
    [["Esc"], "Clear the selected reason"],
  ]],
  ["Batch triage", [
    [["J", "K"], "Move through the queue"], [["Enter"], "Open the selected document"],
    [["←", "→"], "Previous or next document, while one is open"], [["Esc"], "Back to the queue"],
  ]],
  ["Anywhere", [[["Ctrl", "K"], "Search pages, samples and actions (⌘K on a Mac)"], [["/"], "Search"],
    [["?"], "Show these shortcuts"], [["T"], "Switch between light and dark"]]],
];

export default function ShortcutsDialog({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onClose]);
  return (
    <div className="dialog-backdrop" onClick={onClose}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="shortcuts-title" tabIndex={-1} ref={ref}
           onClick={(e) => e.stopPropagation()}>
        <header>
          <h2 id="shortcuts-title">Keyboard shortcuts</h2>
          <button className="btn quiet icon" aria-label="Close" onClick={onClose}>✕</button>
        </header>
        <dl className="keys">
          {GROUPS.map(([title, rows]) => (
            <div key={title} className="contents">
              <h3>{title}</h3>
              {rows.map(([keys, what]) => (
                <div key={what} className="contents">
                  <dt>{keys.map((k) => <kbd key={k}>{k}</kbd>)}</dt>
                  <dd>{what}</dd>
                </div>
              ))}
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
