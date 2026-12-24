import { createContext, useCallback, useContext, useState, type CSSProperties, type ReactNode } from "react";

type Tone = "info" | "success" | "error";
type Notify = (message: string, tone?: Tone) => void;
interface Toast {
  id: number;
  message: string;
  tone: Tone;
  leaving?: boolean;
}

const ToastContext = createContext<Notify>(() => {});
const COLOR: Record<Tone, string> = { info: "var(--civic)", success: "var(--pass)", error: "var(--fail)" };
let next = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const dismiss = useCallback((id: number) => {
    setToasts((all) => all.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), 200);
  }, []);
  const notify = useCallback<Notify>(
    (message, tone = "info") => {
      const id = ++next;
      setToasts((all) => [...all.slice(-2), { id, message, tone }]);
      setTimeout(() => dismiss(id), 4500);
    },
    [dismiss],
  );
  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast${t.leaving ? " leaving" : ""}`} style={{ "--tone": COLOR[t.tone] } as CSSProperties}>
            <span>{t.message}</span>
            <button aria-label="Dismiss" onClick={() => dismiss(t.id)}>
              ✕
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
