import { useEffect, useMemo, useRef, useState } from "react";
import { IconBook, IconDoc, IconQueue, IconSearch } from "./Icons";

// Ctrl/Cmd+K: jump to a page, open a sample, or run an action.
export default function CommandPalette({ samples, actions, onClose }) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const list = useRef(null);
  const items = useMemo(() => {
    const all = [
      ...actions,
      ...samples.map((s) => ({
        group: "Open a sample", label: s.title, hint: s.kind, icon: s.kind === "Bank statement" ? IconQueue : IconDoc,
        run: () => window.dispatchEvent(new CustomEvent("stubguard:open-sample", { detail: s.name })),
      })),
    ];
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return all.filter((it) => words.every((w) => `${it.label} ${it.hint || ""} ${it.group}`.toLowerCase().includes(w)));
  }, [q, samples, actions]);

  useEffect(() => setI(0), [q]);
  useEffect(() => {
    list.current?.querySelector(`[data-i="${i}"]`)?.scrollIntoView({ block: "nearest" });
  }, [i]);

  const choose = (it) => { onClose(); it.run(); };
  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setI((x) => Math.min(items.length - 1, x + 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setI((x) => Math.max(0, x - 1)); }
    if (e.key === "Enter" && items[i]) choose(items[i]);
    if (e.key === "Escape") onClose();
  };
  let last = null;
  return (
    <div className="dialog-backdrop palette-backdrop" onClick={onClose}>
      <div className="palette" role="dialog" aria-modal="true" aria-label="Search" onClick={(e) => e.stopPropagation()}>
        <div className="palette-input">
          <IconSearch />
          <input autoFocus placeholder="Search pages, samples and actions" value={q} onChange={(e) => setQ(e.target.value)}
                 onKeyDown={onKey} role="combobox" aria-expanded="true" aria-controls="palette-list"
                 aria-activedescendant={items[i] ? `palette-${i}` : undefined} />
          <kbd>Esc</kbd>
        </div>
        <ul className="palette-list" id="palette-list" role="listbox" ref={list}>
          {items.map((it, n) => {
            const head = it.group !== last ? <li className="palette-group" role="presentation">{it.group}</li> : null;
            last = it.group;
            const Icon = it.icon || (it.group === "Go to" ? IconBook : IconDoc);
            return [head,
              <li key={`${it.group}-${it.label}`} id={`palette-${n}`} data-i={n} role="option" aria-selected={n === i}
                  className="palette-item" onMouseMove={() => setI(n)} onClick={() => choose(it)}>
                <Icon />
                <span>{it.label}</span>
                {it.hint && <span className="hint">{it.hint}</span>}
              </li>];
          })}
          {!items.length && <li className="palette-empty">Nothing matches "{q}".</li>}
        </ul>
      </div>
    </div>
  );
}