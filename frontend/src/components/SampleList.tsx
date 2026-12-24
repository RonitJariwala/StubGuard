import { cssVars } from "../lib/css";
import type { Sample } from "../types";

const GROUPS: [Sample["group"], string, string][] = [
  ["genuine", "Genuine", "Should come back low risk."],
  ["altered", "Altered", "Each one was changed in a different way."],
  ["case", "Case files", "Open these together in Batch triage. Some only show a problem next to each other."],
];

export default function SampleList({ samples, onPick }: { samples: Sample[]; onPick: (s: Sample) => void }) {
  return (
    <div className="samples">
      {GROUPS.map(([key, title, note]) => (
        <section key={key} className="sample-group">
          <h3>{title}</h3>
          <p>{note}</p>
          <ul className="sample-list">
            {samples.filter((s) => s.group === key).map((s, i) => (
              <li key={s.name} style={cssVars({ "--i": i })}>
                <button onClick={() => onPick(s)}>
                  <span className="t">{s.title}</span>
                  <span className="tag">{s.kind}</span>
                  <span className="d">{s.description}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
