import { useRef, useState, type ReactNode } from "react";

interface Props {
  multiple?: boolean;
  compact?: boolean;
  onFiles: (files: File[]) => void;
  children: ReactNode;
}

export default function Dropzone({ multiple = false, compact = false, onFiles, children }: Props) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const take = (list: FileList | null) => {
    const files = [...(list || [])].filter((f) => /\.(pdf|png|jpe?g)$/i.test(f.name));
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };
  return (
    <div className={`dropzone${over ? " over" : ""}${compact ? " compact" : ""}`} role="button" tabIndex={0}
         onClick={() => input.current?.click()}
         onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.current?.click())}
         onDragOver={(e) => { e.preventDefault(); setOver(true); }}
         onDragLeave={() => setOver(false)}
         onDrop={(e) => { e.preventDefault(); e.stopPropagation(); setOver(false); take(e.dataTransfer.files); }}>
      <input ref={input} type="file" hidden accept=".pdf,.png,.jpg,.jpeg" multiple={multiple}
             onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
      {children}
    </div>
  );
}
