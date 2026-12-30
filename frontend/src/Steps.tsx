import { DECISIONS, found, TOOLS } from "./words";
import { Arabic } from "./parts";

/** The list of things the agent did. The live page and the replay both use it. */
export default function Steps({ events, working }: { events: any[]; working: boolean }) {
  const results = new Map(events.filter((e) => e.kind === "tool_result").map((e) => [e.call, e]));
  const called = new Set(events.filter((e) => e.kind === "tool_call").map((e) => e.call));
  return <ol className="steps" aria-live="polite">
    {events.map((e, i) => {
      if (e.kind === "tool_call") return <Step key={i} call={e} result={results.get(e.call)} />;
      if (e.kind === "tool_result" && !called.has(e.call)) return <li key={i} className="warn"><b>A tool call was not valid</b><p>{e.result.error}</p></li>;
      if (e.kind === "returned") return <li key={i} className="warn"><b>The checks sent the answer back</b><ul>{e.problems.map((p: string) => <li key={p}>{p}</li>)}</ul></li>;
      if (e.kind === "recommendation") return <li key={i} className="good"><b>The recommendation passed every check</b><p>{DECISIONS[e.result.decision]}</p></li>;
      if (e.kind === "failed") return <li key={i} className="bad"><b>Stopped</b><p>{e.message}</p></li>;
      if (e.kind === "resumed") return <li key={i}><b>Continued from the last saved step</b></li>;
      if (e.kind === "decision") return <li key={i}><b>Manager: {({ approve: "approved", reject: "rejected", investigate: "asked for more work" } as any)[e.action]}</b><p>{e.note}</p></li>;
      return null;
    })}
    {working && <li className="busy"><b>Deciding what to do next…</b></li>}
  </ol>;
}

function Step({ call, result }: { call: any; result?: any }) {
  return <li className={!result ? "busy" : result.ok ? "" : "warn"}>
    <b>{TOOLS[call.tool] ?? call.tool}{call.args.requirement_id ? ` for ${call.args.requirement_id}` : ""}</b>
    <p className="quiet">{call.why}</p>
    {result && <p><Arabic>{found(call.tool, result.result)}</Arabic></p>}
    {result && <details><summary>Details · {result.seconds} s</summary>
      <Data value={{ asked: call.args, answer: result.result }} /></details>}
  </li>;
}

const Data = ({ value }: { value: unknown }) => <pre dir="auto">{JSON.stringify(value, null, 2)}</pre>;
