import type { Box, Reason, Spot } from "../types";

function overlap(a: Box, b: Box): number {
  const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const small = Math.min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) || 1;
  return (ix * iy) / small;
}

const union = (a: Box, b: Box): Box => [
  Math.min(a[0], b[0]),
  Math.min(a[1], b[1]),
  Math.max(a[2], b[2]),
  Math.max(a[3], b[3]),
];

// One spot per location; reasons pointing at the same place share it.
export function groupMarks(reasons: Reason[]): Spot[] {
  const spots: Spot[] = [];
  for (const r of reasons) {
    for (const b of r.boxes) {
      const s = spots.find((x) => overlap(x.box, b) > 0.5);
      if (!s) {
        spots.push({ box: [...b], ns: [r.n], status: r.status });
      } else {
        s.box = union(s.box, b);
        if (!s.ns.includes(r.n)) s.ns.push(r.n);
        if (r.status === "fail") s.status = "fail";
      }
    }
  }
  spots.forEach((s) => s.ns.sort((a, b) => a - b));
  return spots;
}

// Merge boxes that sit on the same row of the page.
export function rows(boxes: Box[], limit = 2): Box[] {
  const out: Box[] = [];
  for (const b of [...boxes].sort((x, y) => x[1] - y[1])) {
    const last = out[out.length - 1];
    if (last && Math.abs(last[1] - b[1]) < 4) out[out.length - 1] = union(last, b);
    else out.push([...b]);
  }
  return out.slice(0, limit);
}
