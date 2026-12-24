import { useEffect, useRef, useState } from "react";

const hasFiles = (e: DragEvent) => [...(e.dataTransfer?.types || [])].includes("Files");

// Drop files anywhere on the page; the visible page decides what to do with them.
export default function GlobalDrop({ label }: { label: string }) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);
  useEffect(() => {
    const enter = (e: DragEvent) => { if (hasFiles(e)) { depth.current += 1; setOver(true); } };
    const leave = (e: DragEvent) => { if (hasFiles(e) && --depth.current <= 0) { depth.current = 0; setOver(false); } };
    const overFn = (e: DragEvent) => { if (hasFiles(e)) e.preventDefault(); };
    const reset = () => { depth.current = 0; setOver(false); };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      const files = [...(e.dataTransfer?.files || [])].filter((f) => /\.(pdf|png|jpe?g)$/i.test(f.name));
      if (files.length) window.dispatchEvent(new CustomEvent("stubguard:files", { detail: files }));
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragleave", leave);
    window.addEventListener("dragover", overFn);
    window.addEventListener("drop", reset, true);      // runs first, even if a drop zone takes the files
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("drop", reset, true);
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("dragover", overFn);
      window.removeEventListener("drop", drop);
    };
  }, []);
  if (!over) return null;
  return (
    <div className="drop-overlay" aria-hidden="true">
      <div>{label}<span>PDF, PNG or JPG</span></div>
    </div>
  );
}

export function useDroppedFiles(handler: (files: File[]) => void, active: boolean): void {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    if (!active) return;
    const on = (e: Event) => ref.current((e as CustomEvent<File[]>).detail);
    window.addEventListener("stubguard:files", on);
    return () => window.removeEventListener("stubguard:files", on);
  }, [active]);
}
