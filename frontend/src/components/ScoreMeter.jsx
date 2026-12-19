export default function ScoreMeter({ score }) {
  return (
    <div className="meter">
      <div className="meter-bar" role="img" aria-label={`Risk ${score} of 100`}>
        <span style={{ width: "30%", background: "var(--meter-low)" }} />
        <span style={{ width: "40%", background: "var(--meter-review)" }} />
        <span style={{ width: "30%", background: "var(--meter-high)" }} />
        <i className="meter-marker" style={{ left: `${score}%` }} />
      </div>
      <div className="meter-scale" aria-hidden="true">
        <span style={{ width: "30%" }}>Low</span>
        <span style={{ width: "40%" }}>Review</span>
        <span style={{ width: "30%" }}>High</span>
      </div>
      <p className="meter-score num">Risk {score} of 100</p>
    </div>
  );
}
