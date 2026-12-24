import { useEffect, useRef, useState, type ReactNode } from "react";

// Slides in from the right and back out. Its contents get the animated close as a function,
// so their own close buttons animate too.
export default function Drawer({ onClose, children }: { onClose: () => void; children: (close: () => void) => ReactNode }) {
  const [leaving, setLeaving] = useState(false);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const close = () => {
    setLeaving(true);
    setTimeout(() => closeRef.current(), 200);
  };
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && close();
    document.addEventListener("keydown", esc);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", esc);
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <>
      <div className={`drawer-backdrop${leaving ? " leaving" : ""}`} onClick={close} />
      <div className={`drawer${leaving ? " leaving" : ""}`} role="dialog" aria-modal="true">
        {children(close)}
      </div>
    </>
  );
}
