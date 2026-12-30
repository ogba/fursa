import { useCallback, useEffect, useState } from "react";

export type Role = "analyst" | "manager";
export type Mode = "live" | "offline";

export const getRole = () => (localStorage.getItem("role") === "manager" ? "manager" : "analyst") as Role;

/** Call the server. An error becomes a normal sentence that we can show. */
export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "X-Role": getRole() };
  const isFile = body instanceof FormData;
  if (body && !isFile) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body: isFile ? body : body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("I can't reach the app's server. Is Docker still running?");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again.");
  return data;
}

/** Load data for a page. Call reload() after a change. */
export function useData<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let current = true;
    api<T>(path)
      .then((value) => current && (setData(value), setError("")))
      .catch((e) => current && setError(e.message));
    return () => { current = false; };
  }, [path, turn]);
  const reload = useCallback(() => setTurn((n) => n + 1), []);
  return { data, error, reload, setData };
}

/** Run a button's action once at a time, and keep its error message. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try { await action(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }
  return { busy, error, run };
}
