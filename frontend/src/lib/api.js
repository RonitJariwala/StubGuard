async function request(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      message = (await res.json()).detail || message;
    } catch {}
    throw new Error(message);
  }
  return res.json();
}

function form(settings, extra) {
  const body = new FormData();
  body.append("use_ml", settings.useMl);
  body.append("use_registry", settings.useRegistry);
  for (const [k, v] of Object.entries(extra)) body.append(k, v);
  return { method: "POST", body };
}

export const getInfo = () => request("/api/info");
export const getSamples = () => request("/api/samples");
export const analyzeSample = (name, settings) => request("/api/analyze", form(settings, { sample: name }));
export const analyzeFile = (file, settings) => request("/api/analyze", form(settings, { file }));

export const crosscheck = (ids) =>
  request("/api/crosscheck", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });

export const saveDecision = (id, label) =>
  request("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, label }),
  });
