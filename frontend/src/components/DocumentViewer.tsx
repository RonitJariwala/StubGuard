import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { cssVars } from "../lib/css";
import { groupMarks } from "../lib/marks";
import type { Box, DocResult, Focus, Spot } from "../types";

export type View = "uploaded" | "compare" | "original";

export const ZOOMS = [1, 1.5, 2, 3];

interface MarksProps {
  page: { width: number; height: number };
  spots: Spot[];
  active?: number | null;
  onHover?: (n: number | null) => void;
  onPick?: (n: number) => void;
  color?: string;
}

export function Marks({ page, spots, active, onHover, onPick, color }: MarksProps) {
  const W = page.width;
  const r = W * 0.0105;
  const fs = r * 1.15;
  const pad = W * 0.003;
  return (
    <svg className="marks" viewBox={`0 0 ${page.width} ${page.height}`} preserveAspectRatio="none">
      {spots.map((s, i) => {
        const [x0, t, x1, b] = s.box;
        const col = color || (s.status === "fail" ? "var(--mark-fail)" : "var(--mark-warn)");
        const label = s.ns.join(", ");
        const w = Math.max(2 * r, label.length * fs * 0.62 + r);
        const cy = (t + b) / 2;
        const right = x0 - pad - r * 0.4;
        const on = active != null && s.ns.includes(active);
        const dim = active != null && !on;
        return (
          <g key={i} className={`mark${on ? " on" : ""}${dim ? " dim" : ""}`} style={cssVars({ "--i": s.ns[0] - 1 })}
             onMouseEnter={() => onHover?.(s.ns[0])} onMouseLeave={() => onHover?.(null)}
             onClick={(e) => { e.stopPropagation(); onPick?.(s.ns[0]); }}>
            <title>{`Reason ${label}`}</title>
            <rect className="box" x={x0 - pad} y={t - pad} width={x1 - x0 + 2 * pad} height={b - t + 2 * pad}
                  rx={pad} stroke={col} pathLength="1" vectorEffect="non-scaling-stroke" />
            <g className="pill">
              <rect x={right - w} y={cy - r} width={w} height={2 * r} rx={r} fill={col} />
              <text x={right - w / 2} y={cy} fill="#fff" fontSize={fs} fontWeight="700"
                    textAnchor="middle" dominantBaseline="central">{label}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}

interface Props {
  doc: DocResult;
  active: number | null;
  onHover: (n: number | null) => void;
  onPick: (n: number) => void;
  focus: Focus | null;
  view: View;
  setView: (v: View) => void;
  zoom: number;
  setZoom: (z: number) => void;
  marksOn: boolean;
  setMarksOn: (on: boolean) => void;
}

export default function DocumentViewer(props: Props) {
  const { doc, active, onHover, onPick, focus, view, setView, zoom, setZoom, marksOn, setMarksOn } = props;
  const scroller = useRef<HTMLDivElement>(null);
  const pageRef = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);

  const spots = useMemo(() => groupMarks(doc.reasons), [doc]);
  const revision = doc.reasons.find((r) => r.check_id === "forensics.revision_diff");
  const originalSpots = useMemo(
    (): Spot[] =>
      (doc.original?.changes || [])
        .map((c) => c.box)
        .filter((b): b is Box => !!b)
        .map((box) => ({ box, ns: [revision?.n ?? 0], status: "orig" })),
    [doc, revision],
  );

  // Start the compare handle just right of the edited values, so the originals show first.
  const changed = (doc.original?.changes || []).map((c) => c.box).filter((b): b is Box => !!b);
  const startSplit = changed.length
    ? Math.min(96, (Math.max(...changed.map((b) => b[2])) / doc.page.width) * 100 + 3) : 50;
  const knobTop = changed.length ? (changed[0][1] / doc.page.height) * 100 : 50;
  const [split, setSplit] = useState(startSplit);
  useEffect(() => setSplit(startSplit), [doc.id, view, startSplit]);

  useEffect(() => {
    if (!focus || !scroller.current || !pageRef.current) return;
    const s = spots.find((s) => s.ns.includes(focus.n));
    if (!s) return;
    const el = scroller.current;
    const pg = pageRef.current;
    const k = pg.clientWidth / doc.page.width;
    const cx = pg.offsetLeft + ((s.box[0] + s.box[2]) / 2) * k;
    const cy = pg.offsetTop + ((s.box[1] + s.box[3]) / 2) * k;
    el.scrollTo({ left: cx - el.clientWidth / 2, top: cy - el.clientHeight / 2, behavior: "smooth" });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- scroll only when a new focus request arrives
  }, [focus]);

  const moveSplit = (e: PointerEvent<HTMLDivElement>) => {
    if (!pageRef.current) return;
    const r = pageRef.current.getBoundingClientRect();
    setSplit(Math.min(100, Math.max(0, ((e.clientX - r.left) / r.width) * 100)));
  };
  const original = doc.original;
  const compare = view === "compare" && original;
  const pageHandlers = compare ? {
    onPointerDown: (e: PointerEvent<HTMLDivElement>) => { dragging.current = true; e.currentTarget.setPointerCapture(e.pointerId); moveSplit(e); },
    onPointerMove: (e: PointerEvent<HTMLDivElement>) => dragging.current && moveSplit(e),
    onPointerUp: () => { dragging.current = false; },
  } : {};
  const zi = ZOOMS.indexOf(zoom);
  const blue = { color: "var(--mark-orig)" };

  return (
    <div>
      <div className="viewer-tools">
        {doc.original && (
          <div className="segmented" role="group" aria-label="Version">
            {([["uploaded", "As uploaded"], ["compare", "Compare"], ["original", "First saved"]] as [View, string][]).map(([k, label]) => (
              <button key={k} aria-pressed={view === k} onClick={() => setView(k)}>{label}</button>
            ))}
          </div>
        )}
        <label className="switch">
          <input type="checkbox" checked={marksOn} onChange={(e) => setMarksOn(e.target.checked)} />
          <span className="track" />
          <span>Marks</span>
        </label>
        <span className="spacer" />
        <div className="segmented" role="group" aria-label="Zoom">
          <button aria-label="Zoom out" disabled={zi <= 0} onClick={() => setZoom(ZOOMS[zi - 1])}>−</button>
          <button onClick={() => setZoom(1)} className="num" title="Fit to width">{Math.round(zoom * 100)}%</button>
          <button aria-label="Zoom in" disabled={zi >= ZOOMS.length - 1} onClick={() => setZoom(ZOOMS[zi + 1])}>+</button>
        </div>
      </div>

      <div className="viewer" ref={scroller}>
        <div className="page" ref={pageRef} style={{ width: `${zoom * 100}%`, cursor: compare ? "ew-resize" : undefined }}
             {...pageHandlers}>
          {compare ? (
            <>
              <img src={original.image} alt="The file as first saved" draggable={false} />
              {marksOn && (
                <div className="compare-layer" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}>
                  <Marks page={original} spots={originalSpots} {...blue} />
                </div>
              )}
              <div className="compare-layer" style={{ clipPath: `inset(0 0 0 ${split}%)` }}>
                <img src={doc.page.image} alt="The file as uploaded" draggable={false} />
                {marksOn && <Marks page={doc.page} spots={spots} active={active} onHover={onHover} onPick={onPick} />}
              </div>
              <span className="compare-label start">First saved</span>
              <span className="compare-label end">As uploaded</span>
              <div className="compare-handle" style={{ left: `${split}%` }} role="slider" tabIndex={0}
                   aria-label="Compare the first saved version with the uploaded one"
                   aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(split)}
                   onKeyDown={(e) => {
                     if (e.key === "ArrowLeft") { e.stopPropagation(); setSplit((s) => Math.max(0, s - 5)); }
                     if (e.key === "ArrowRight") { e.stopPropagation(); setSplit((s) => Math.min(100, s + 5)); }
                   }}>
                <span aria-hidden="true" style={{ top: `${knobTop}%` }}>⇆</span>
              </div>
            </>
          ) : view === "original" && original ? (
            <>
              <img src={original.image} alt="The file as first saved" draggable={false} />
              {marksOn && <Marks page={original} spots={originalSpots} {...blue} />}
            </>
          ) : (
            <>
              <img src={doc.page.image} alt={doc.name} draggable={false} />
              {marksOn && <Marks page={doc.page} spots={spots} active={active} onHover={onHover} onPick={onPick} />}
            </>
          )}
        </div>
      </div>
      <p className="viewer-note">
        {compare
          ? "Drag across the page to compare the version saved first with the one uploaded."
          : view === "original"
            ? "Recovered from inside the uploaded PDF. Blue boxes are values that were changed later."
            : spots.length
              ? "Hover or click a mark to see its reason. Press ? for keyboard shortcuts."
              : "Nothing on the page was flagged."}
      </p>
    </div>
  );
}
