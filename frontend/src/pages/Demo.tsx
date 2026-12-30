import { api, useAction, useData, type Role } from "../api";
import { Loading, Problem, Status, Title, Verdict } from "../parts";
import StartButtons from "../StartButtons";
import { time } from "../words";

export default function Demo({ role, live, model }: { role: Role; live: boolean; model?: string }) {
  const { data, error, reload } = useData<any[]>("/scenarios");
  const reset = useAction();
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const start = () => confirm("Delete all assessments and changes, and start fresh? Recordings are kept.") && reset.run(async () => { await api("/demo/reset", "POST"); reload(); });
  return <>
    <Title note="Real tenders with simulated requirement documents. The answer is worked out each time, never stored in advance."
      side={<button disabled={reset.busy} onClick={start}>{reset.busy ? "Resetting…" : "Reset the demo"}</button>}>Five stories to show</Title>
    <Problem text={reset.error} />
    {live ? <p className="notice good">OpenAI is connected ({model}).</p> :
      <p className="notice">No OpenAI key yet, so only the offline rules can run. Add <code>OPENAI_API_KEY</code> to the <code>.env</code> file, then run <code>make demo</code>.</p>}
    <ol className="stories">{data.map((s) => <li key={s.id}>
      <div><h2>{s.name}</h2><p className="quiet"><a href={`#/tenders/${s.ref}`}>{s.title_en}</a>, {s.agency_en}</p><p>{s.problem}</p><p><b>Watch for:</b> {s.show}</p></div>
      <div>
        <p className="quiet">We expect: {s.expected}</p>
        <StartButtons body={{ ref: s.ref, scenario: s.id }} role={role} live={live} label="Run" />
        {s.latest && <p>Last run: <a href={`#/assessments/${s.latest.id}`}>version {s.latest.version}</a> <Verdict is={s.latest.decision} /> <Status is={s.latest.status} /></p>}
        {s.recording && <p><a href={`#/replay/${s.id}`}>Play the recording</a> <small>{s.recording.mode === "live" ? "OpenAI run" : "offline rules"}, {time(s.recording.recorded_at)}</small></p>}
      </div></li>)}</ol>
  </>;
}
