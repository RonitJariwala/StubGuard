import type { Row } from "../hooks/useBatchQueue";
import { BANDS } from "../lib/format";

export type SortKey = "risk" | "name";
export interface Sort {
  key: SortKey;
  dir: number;
}

interface Props {
  rows: Row[];
  cursor: string | null;
  sort: Sort;
  onSort: (key: SortKey) => void;
  onOpen: (key: string) => void;
}

export default function QueueTable({ rows, cursor, sort, onSort, onOpen }: Props) {
  const arrow = (key: SortKey) => (sort.key === key ? (sort.dir < 0 ? " ▼" : " ▲") : "");
  return (
    <div className="table-wrap">
      <table className="queue">
        <thead>
          <tr>
            <th aria-sort={sort.key === "name" ? (sort.dir < 0 ? "descending" : "ascending") : "none"}>
              <button className="btn quiet small" onClick={() => onSort("name")}>Document{arrow("name")}</button>
            </th>
            <th>Type</th>
            <th aria-sort={sort.key === "risk" ? (sort.dir < 0 ? "descending" : "ascending") : "none"}>
              <button className="btn quiet small" onClick={() => onSort("risk")}>Risk{arrow("risk")}</button>
            </th>
            <th>Result</th>
            <th>Main reason</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.key}
              id={`row-${r.key}`}
              tabIndex={r.doc ? 0 : -1}
              className={`${r.band ? `band-${r.band}` : ""}${cursor === r.key ? " cursor" : ""}`}
              onClick={() => r.doc && onOpen(r.key)}
              onKeyDown={(e) => e.key === "Enter" && r.doc && onOpen(r.key)}
            >
              <td className="doc-name">{r.name.replace(/_/g, "_\u200b")}</td>
              <td className="kind-cell" data-label="Type">{r.kind}</td>
              <td data-label="Risk">
                {r.status === "checking" ? (
                  <span className="muted"><span className="spinner" /> Checking</span>
                ) : r.status === "queued" ? (
                  <span className="muted">Waiting</span>
                ) : (
                  r.risk != null && (
                    <span className="mini-meter num">
                      <span className="bar"><span style={{ width: `${r.risk}%` }} /></span>
                      {r.risk}
                    </span>
                  )
                )}
              </td>
              <td data-label="Result">
                {r.status === "error" ? (
                  <span className="status-fail">Unreadable</span>
                ) : (
                  r.band && <span className="band-text">{BANDS[r.band].label}</span>
                )}
              </td>
              <td className="reason-cell">{r.reason}</td>
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={5} className="muted">No documents match this filter.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
