import { useCallback, useEffect, useState } from "react";
let auth = "";
export const setPassword = (p: string) => { auth = "Basic " + btoa("admin:" + p); };
export async function api<T = any>(path: string, method = "GET", body?: object | FormData): Promise<T> {
  const form = body instanceof FormData;
  const headers: Record<string, string> = { Authorization: auth };
  if (body && !form) headers["Content-Type"] = "application/json";
  const r = await fetch("/api" + path, { method, headers, credentials: "omit",
    body: body ? (form ? body : JSON.stringify(body)) : undefined });
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail
    : data?.detail?.map((d: any) => `${d.loc.at(-1)}: ${d.msg}`).join(", ") ?? `Request failed (${r.status}). Is the backend running?`);
  return data as T;
}
export function useData<T>(path: string, initial: T) {
  const [data, setData] = useState<T>(initial);
  const [error, setError] = useState("");
  const load = useCallback(() => api<T>(path).then(d => { setData(d); setError(""); })
    .catch(e => setError(e.message)), [path]);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [load]);
  return { data, error, load };
}
export async function run(fn: () => Promise<unknown>, ok = "Saved") {
  try { await fn(); alert(ok); } catch (e: any) { alert(e.message); }
}
