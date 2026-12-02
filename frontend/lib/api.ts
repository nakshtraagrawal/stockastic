export const API = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}/api${path}`, {
    cache: "no-store",
    headers: { "content-type": "application/json" },
    ...init,
  });
  if (!r.ok) {
    let msg = `${r.status}`;
    try { msg = (await r.json()).detail ?? msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}

export const post = <T = any>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });

export const STAGES = ["news", "chart", "context", "decision", "critic", "rulebook", "order"] as const;
export type Stage = (typeof STAGES)[number];

export type StageMsg = { stage: string; status: "ok" | "skipped" | "error"; data: any; ts: string };
