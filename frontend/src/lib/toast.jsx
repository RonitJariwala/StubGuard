import { createContext, useCallback, useContext, useState } from "react";

const ToastContext = createContext(() => {});
let next = 0;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const dismiss = useCallback((id) => {
    setToasts((all) => all.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), 200);
  }, []);
  const notify = useCallback((message, tone = "info") => {
    const id = ++next;
    setToasts((all) => [...all.slice(-2), { id, message, tone }]);
    setTimeout(() => dismiss(id), 4500);
  }, [dismiss]);
  const color = { info: "var(--civic)", success: "var(--pass)", error: "var(--fail)" };
  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast${t.leaving ? " leaving" : ""}`} style={{ "--tone": color[t.tone] }}>
            <span>{t.message}</span>
            <button aria-label="Dismiss" onClick={() => dismiss(t.id)}>✕</button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);