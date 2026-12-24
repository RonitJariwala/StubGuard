import { rows } from "../lib/marks";
import type { Box, Page } from "../types";

const HEIGHT = 30;

function Region({ page, region, boxes, color }: { page: Page; region: Box; boxes: Box[]; color: string }) {
  const [x0, y0, x1, y1] = region;
  const w = x1 - x0;
  const h = y1 - y0;
  const pad = page.width * 0.003;
  return (
    <svg width={(HEIGHT * w) / h} height={HEIGHT} viewBox={`${x0} ${y0} ${w} ${h}`} aria-hidden="true">
      <image href={page.image} x="0" y="0" width={page.width} height={page.height} preserveAspectRatio="none" />
      {boxes.map((b, i) => (
        <rect key={i} x={b[0] - pad} y={b[1] - pad} width={b[2] - b[0] + 2 * pad} height={b[3] - b[1] + 2 * pad}
              fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  );
}

// The row's label on the left, then a close-up of the flagged amount.
export default function Evidence({ page, boxes, color, caption }: { page: Page; boxes: Box[]; color: string; caption?: string }) {
  const W = page.width;
  const H = page.height;
  return rows(boxes).map((row, i) => {
    const [bx0, t, bx1, b] = row;
    const h = Math.max(b - t, H * 0.008);
    const top = Math.max(0, t - 0.45 * h);
    const bottom = Math.min(H, b + 0.45 * h);
    const labL = W * 0.04;
    const labR = W * 0.22;
    const amtL = Math.max(labR, bx0 - 4.2 * h);
    const amtR = Math.min(W, bx1 + 2.4 * h);
    const inRow = boxes.filter((x) => x[1] < bottom && x[3] > top);
    return (
      <div key={i}>
        {caption && i === 0 && <div className="crop-label">{caption}</div>}
        <div className="crop">
          {amtL <= labR + h ? (
            <Region page={page} region={[labL, top, amtR, bottom]} boxes={inRow} color={color} />
          ) : (
            <>
              <Region page={page} region={[labL, top, labR, bottom]} boxes={[]} color={color} />
              <span className="dots" aria-hidden="true">…</span>
              <Region page={page} region={[amtL, top, amtR, bottom]} boxes={inRow} color={color} />
            </>
          )}
        </div>
      </div>
    );
  });
}
