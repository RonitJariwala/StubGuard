import { useEffect, useState } from "react";

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// The marker slides to the score while the number counts up to it.
export default function ScoreMeter({ score }) {
  const [shown, setShown] = useState(reduced() ? score : 0);
  useEffect(() => {
    if (reduced()) { setShown(score); return; }
    let frame;
    const start = performance.now();
    const from = 0;
    const tick = (now) => {
      const t = Math.min(1, (now - start) / 700);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(Math.round(from + (score - from) * eased));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [score]);
  return (
    <div className="meter">
      <div className="meter-bar" role="img" aria-label={`Risk ${score} of 100`}>
        <span style={{ width: "30%", background: "var(--meter-low)" }} />
        <span style={{ width: "40%", background: "var(--meter-review)" }} />
        <span style={{ width: "30%", background: "var(--meter-high)" }} />
        <i className="meter-marker" style={{ left: `${shown}%` }} />
      </div>
      <div className="meter-scale" aria-hidden="true">
        <span style={{ width: "30%" }}>Low</span>
        <span style={{ width: "40%" }}>Review</span>
        <span style={{ width: "30%" }}>High</span>
      </div>
      <p className="meter-score num" aria-hidden="true">Risk {shown} of 100</p>
    </div>
  );
}