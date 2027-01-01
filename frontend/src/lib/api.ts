import { useCallback, useEffect, useState } from "react";
import { t, tx } from "./i18n";

export type Decision = "bid" | "bid_with_partner" | "raise_price" | "no_bid" | "ask_first";
export type RunStatus = "running" | "stopped" | "waiting" | "approved" | "rejected";
type Mode = "live" | "offline";
export type ShortRun = {
  id: string;
  tender_id: string;
  number: number;
  status: RunStatus;
  mode: Mode;
  created_at: string;
  seconds: number;
  decision: Decision | null;
};
export type Tender = {
  id: string;
  title: string;
  title_ar: string;
  agency: string;
  agency_ar: string;
  field: string;
  sector?: string;
  sector_ar?: string;
  short?: string;
  short_ar?: string;
  value: number | null;
  months: number | null;
  closing: string | null;
  reference: string | null;
  issued: string | null;
  logo?: string;
  practice?: boolean;
  own_file?: boolean;
  source?: string;
  file: { name: string; size: number; pages: number; pdf: boolean };
  runs: ShortRun[];
  document: string;
  requirements: { id: string; text: string; page: number }[];
};
/** One step of a run. "kind" says which one, the rest depends on it. */
export type Step = {
  id: number;
  at: string;
  kind: "node" | "tool_call" | "tool_result" | "returned" | "accepted" | "decision" | "stopped" | "answered";
  [key: string]: any;
};
export type Run = ShortRun & {
  previous: ShortRun | null;
  result: any;
  usage: Record<string, number>;
  error: string;
  decisions: { action: string; note: string; at: string }[];
  trace: string | null;
};
/** One question in the chat, with the steps and the answer of the agent. */
export type ChatQuestion = {
  id: number;
  question: string;
  status: "working" | "answered" | "failed";
  answer: string;
  error: string;
  steps: Step[];
  usage: Record<string, number>;
  seconds: number;
  trace: string | null;
  created_at: string;
};
export type Settings = { live_ready: boolean; model: string; langfuse: string | null };

/** Call the server. An error becomes a normal sentence that we can show. */
export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const isFile = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !isFile ? { "Content-Type": "application/json" } : {},
      body: isFile ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error(t("We can't reach the Fursa server. Check that Docker is running, then try again."));
  }
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(typeof data?.detail === "string" ? tx(data.detail) : t("Something went wrong. Please try again."));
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
    return () => {
      current = false;
    };
  }, [path, turn]);
  const reload = useCallback(() => setTurn((n) => n + 1), []);
  return { data, error, reload, setData };
}

/** Run a button's action once at a time, and keep its error message. onError can show the message somewhere else. */
export function useAction(onError?: (message: string) => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
      onError?.((e as Error).message);
    }
    setBusy(false);
  }
  return { busy, error, run };
}

/** Start the agent on a tender and open the live page. */
export async function analyse(tender: string, mode: Mode) {
  const { id } = await api("/runs", "POST", { tender_id: tender, mode });
  location.hash = `#/runs/${id}/steps`;
}

/** One run and its steps. While the agent works, new steps arrive by themselves.
 *  The browser reconnects on its own and asks only for what it missed. */
export function useRun(id: string) {
  const { data: run, error, reload, setData } = useData<Run>(`/runs/${id}`);
  const [steps, setSteps] = useState<Step[]>([]);
  const [loaded, setLoaded] = useState(false);
  const status = run?.status;
  useEffect(() => {
    if (!status) return;
    const source = new EventSource(`/api/runs/${id}/events`);
    source.onmessage = (message) => {
      const step = JSON.parse(message.data);
      setSteps((old) => (old.some((s) => s.id === step.id) ? old : [...old, step]));
    };
    source.addEventListener("done", () => {
      source.close();
      setLoaded(true);
      if (status === "running") reload();
    });
    return () => source.close();
  }, [id, status, reload]);
  return { run, steps, loaded, error, setRun: setData };
}

const MILLISECONDS_BETWEEN_UPDATES = 600;

/** The chat about one evaluation. While the agent answers, we ask for the new steps again and again. */
export function useChat(runId: string) {
  const path = `/runs/${runId}/chat`;
  const { data, error: loadError, reload, setData } = useData<ChatQuestion[]>(path);
  const { busy, error: askError, run: act } = useAction();
  const isWorking = data?.at(-1)?.status === "working";
  useEffect(() => {
    if (!isWorking) return;
    const timer = setInterval(reload, MILLISECONDS_BETWEEN_UPDATES);
    return () => clearInterval(timer);
  }, [isWorking, reload]);

  /** Returns false if the server refused the question, so the text stays in the box. */
  async function ask(question: string): Promise<boolean> {
    let wasAccepted = false;
    await act(async () => {
      setData(await api<ChatQuestion[]>(path, "POST", { question }));
      wasAccepted = true;
    });
    return wasAccepted;
  }
  return { questions: data ?? [], isLoaded: data !== null, isWorking, error: askError || loadError, busy, ask };
}
