function overlap(a, b) {
  const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const small = Math.min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) || 1;
  return (ix * iy) / small;
}

// One spot per location; reasons pointing at the same place share it.
export function groupMarks(reasons) {
  const spots = [];
  for (const r of reasons) {
    for (const b of r.boxes) {
      const s = spots.find((s) => overlap(s.box, b) > 0.5);
      if (!s) {
        spots.push({ box: [...b], ns: [r.n], status: r.status });
      } else {
        s.box = [Math.min(s.box[0], b[0]), Math.min(s.box[1], b[1]), Math.max(s.box[2], b[2]), Math.max(s.box[3], b[3])];
        if (!s.ns.includes(r.n)) s.ns.push(r.n);
        if (r.status === "fail") s.status = "fail";
      }
    }
  }
  spots.forEach((s) => s.ns.sort((a, b) => a - b));
  return spots;
}

// Merge boxes that sit on the same row of the page.
export function rows(boxes, limit = 2) {
  const out = [];
  for (const b of [...boxes].sort((a, b) => a[1] - b[1])) {
    const last = out[out.length - 1];
    if (last && Math.abs(last[1] - b[1]) < 4) {
      out[out.length - 1] = [Math.min(last[0], b[0]), Math.min(last[1], b[1]), Math.max(last[2], b[2]), Math.max(last[3], b[3])];
    } else out.push([...b]);
  }
  return out.slice(0, limit);
}
