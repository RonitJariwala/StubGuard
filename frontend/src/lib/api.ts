import type { CrossResult, DocResult, Info, Sample, Settings } from "../types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      message = ((await res.json()) as { detail?: string }).detail || message;
    } catch {
      // the body wasn't JSON; keep the generic message
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

function form(settings: Settings, extra: Record<string, string | Blob>): RequestInit {
  const body = new FormData();
  body.append("use_ml", String(settings.useMl));
  body.append("use_registry", String(settings.useRegistry));
  for (const [k, v] of Object.entries(extra)) body.append(k, v);
  return { method: "POST", body };
}

const json = (data: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

export const getInfo = () => request<Info>("/api/info");
export const getSamples = () => request<Sample[]>("/api/samples");
export const analyzeSample = (name: string, settings: Settings) =>
  request<DocResult>("/api/analyze", form(settings, { sample: name }));
export const analyzeFile = (file: File, settings: Settings) =>
  request<DocResult>("/api/analyze", form(settings, { file }));
export const crosscheck = (ids: string[]) => request<CrossResult[]>("/api/crosscheck", json({ ids }));
export const saveDecision = (id: string, label: "altered" | "genuine") =>
  request<{ saved: boolean }>("/api/feedback", json({ id, label }));
