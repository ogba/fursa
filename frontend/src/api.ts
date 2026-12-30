import { useCallback, useEffect, useState } from "react";
import { t, tx } from "./i18n";
import type { Event } from "./lib/facts";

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
    throw new Error(t("We can't reach the Fursa server. Check that Docker is running, then try again."));
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === "string" ? tx(data.detail) : t("Something went wrong. Please try again."));
  return data;
}

/** Load data for a page. Call reload() after a change. An empty path loads nothing. */
export function useData<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!path) return;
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

/** One evaluation and its events. While the agent works, new events arrive by themselves.
 *  The browser reconnects on its own and asks only for what it missed. */
export function useRun(id: string) {
  const { data: run, error, reload, setData } = useData(id && `/assessments/${id}`);
  const [events, setEvents] = useState<Event[]>([]);
  const [loaded, setLoaded] = useState(false);
  const status = run?.status;
  useEffect(() => {
    if (!status) return;
    const source = new EventSource(`/api/assessments/${id}/events`);
    source.onmessage = (message) => {
      const event = JSON.parse(message.data);
      setEvents((old) => (old.some((e) => e.id === event.id) ? old : [...old, event]));
    };
    source.addEventListener("done", () => { source.close(); setLoaded(true); if (status === "running") reload(); });
    return () => source.close();
  }, [id, status, reload]);
  return { run, events, loaded, error, setRun: setData };
}
