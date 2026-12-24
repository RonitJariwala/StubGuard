import { useMemo, useRef, useState } from "react";
import { analyzeFile, analyzeSample, crosscheck } from "../lib/api";
import { docKind } from "../lib/format";
import type { Band, CrossResult, DocResult, Reason, Settings } from "../types";

export interface Source {
  name: string;
  file?: File;
  sample?: string;
}

export interface QueueItem {
  key: string;
  name: string;
  source: Source;
  status: "queued" | "checking" | "done" | "error";
  doc?: DocResult;
  error?: string;
}

export interface Row extends QueueItem {
  risk: number | null;
  band: Band | null;
  reason: string;
  kind: string;
}

interface Blame {
  message: string;
  severity: CrossResult["severity"];
}

// Which documents the server blamed for a disagreement; a "high" blame wins over "review".
export function blameMap(cross: CrossResult[]): Record<string, Blame> {
  const m: Record<string, Blame> = {};
  for (const c of cross) {
    for (const name of c.documents) {
      if (!m[name] || c.severity === "high") m[name] = { message: c.message, severity: c.severity };
    }
  }
  return m;
}

// A cross-document problem becomes reason 1, in the queue and in the detail view.
export function withCross(d: DocResult, hit: Blame | undefined): DocResult {
  if (!hit) return d;
  const first: Reason = { n: 1, check_id: "crosscheck", category: "crossdoc", status: "fail", message: hit.message, boxes: [] };
  return {
    ...d,
    risk_score: Math.max(d.risk_score, hit.severity === "high" ? 90 : 50),
    risk_band: hit.severity === "high" || d.risk_band === "high" ? "high" : "review",
    reasons: [first, ...d.reasons.map((r) => ({ ...r, n: r.n + 1 }))],
  };
}

let counter = 0;

// Checks documents one at a time, then compares the finished ones with each other.
export function useBatchQueue(settings: Settings) {
  const [items, setItems] = useState<QueueItem[]>([]);
  const [cross, setCross] = useState<CrossResult[]>([]);
  const [finished, setFinished] = useState<number | null>(null);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const docs = useRef<Record<string, DocResult>>({});
  const latest = useRef(settings);
  latest.current = settings;

  const update = (key: string, patch: Partial<QueueItem>) =>
    setItems((all) => all.map((it) => (it.key === key ? { ...it, ...patch } : it)));

  const refreshCross = async () => {
    const ids = Object.values(docs.current).map((d) => d.id);
    try {
      setCross(ids.length > 1 ? await crosscheck(ids) : []);
    } catch {
      setCross([]);
    }
  };

  const add = (sources: Source[]) => {
    const fresh: QueueItem[] = sources.map((s) => ({ key: `k${++counter}`, name: s.name, source: s, status: "queued" }));
    setItems((all) => [...all, ...fresh]);
    for (const it of fresh) {
      queue.current = queue.current.then(async () => {
        update(it.key, { status: "checking" });
        try {
          const s = it.source;
          const doc = s.file
            ? await analyzeFile(s.file, latest.current)
            : await analyzeSample(s.sample ?? s.name, latest.current);
          docs.current[it.key] = doc;
          update(it.key, { status: "done", doc });
        } catch (e) {
          update(it.key, { status: "error", error: e instanceof Error ? e.message : String(e) });
        }
      });
    }
    queue.current = queue.current.then(refreshCross).then(() => setFinished(Date.now()));
  };

  const clear = () => {
    setItems([]);
    setCross([]);
    docs.current = {};
  };

  const recheck = () => {
    const sources = items.map((it) => it.source);
    clear();
    add(sources);
  };

  const blamed = useMemo(() => blameMap(cross), [cross]);
  const rows: Row[] = useMemo(
    () =>
      items.map((it) => {
        const doc = it.doc && withCross(it.doc, blamed[it.doc.name]);
        return {
          ...it,
          doc,
          risk: doc?.risk_score ?? null,
          band: doc?.risk_band ?? null,
          reason: it.error || doc?.reasons[0]?.message || (doc ? "No problems found" : ""),
          kind: doc ? docKind(doc) : "",
        };
      }),
    [items, blamed],
  );

  const pending = rows.filter((r) => r.status === "queued" || r.status === "checking").length;
  const need = rows.filter((r) => r.band === "high" || r.band === "review" || r.status === "error").length;
  return { rows, cross, add, clear, recheck, pending, need, finished };
}
