import { useData } from "../api";
import { Arabic, Loading, open, Problem, Status, Title } from "../parts";
import { percent, TOOLS } from "../words";

export default function Monitoring() {
  const { data: d, error } = useData("/monitoring");
  const { data: health } = useData("/health?ask_openai=true");
  if (!d) return error ? <Problem text={error} /> : <Loading />;
  const m = d.model, r = d.runs;
  return <>
    <Title note="Is the app healthy, is the model still accurate, and what does it cost?">Monitoring</Title>
    <div className="figures">
      {health && Object.entries<string>(health).map(([name, value]) => <span key={name}><b className={value === "ok" ? "fine" : "care"}>{value}</b> {name}</span>)}
    </div>
    <div className="two">
      <section>
        <h2>The prediction model on new tenders</h2>
        <p>It learned from {m.trained_on.toLocaleString("en")} older tenders. Each row is a later group it had never seen. “Simple guess” always picks the most common sector.</p>
        <table className="rows plain"><thead><tr><th>File published</th><th>Tenders</th><th>Right</th><th>Simple guess</th><th>Fair score (F1)</th></tr></thead>
          <tbody>{[m.held_out, ...m.weekly].map((w: any) => <tr key={w.period}><td>{w.period}</td><td>{w.rows}</td><td>{percent(w.accuracy)}</td><td>{percent(w.baseline)}</td><td>{w.macro_f1.toFixed(2)}</td></tr>)}</tbody></table>
        <p>For IT tenders in the held-out test: {percent(m.it_precision)} of its IT picks were right, and it found {percent(m.it_recall)} of them all. Retrain if a week drops well below the held-out test.</p>
        <h2>Last runs</h2>
        <table className="rows"><thead><tr><th>Tender</th><th>Status</th><th>Seconds</th><th>Tokens</th><th>Cost</th></tr></thead>
          <tbody>{d.recent.map((x: any) => <tr key={x.id} {...open(`/assessments/${x.id}`)}><td><a href={`#/assessments/${x.id}`}><Arabic>{x.title}</Arabic></a><small>{x.mode === "live" ? "OpenAI" : "Offline rules"}</small></td>
            <td><Status is={x.status} /></td><td>{x.seconds}</td><td>{x.tokens.toLocaleString("en")}</td><td>${x.cost.toFixed(3)}</td></tr>)}</tbody></table>
      </section>
      <aside>
        <h2>The agent</h2>
        <table className="money"><tbody>
          <tr><th scope="row">Assessments</th><td>{r.total}</td></tr><tr><th scope="row">With OpenAI</th><td>{r.live}</td></tr><tr><th scope="row">Stopped with an error</th><td>{r.failed}</td></tr>
          <tr><th scope="row">Answers sent back by the checks</th><td>{r.returned}</td></tr><tr><th scope="row">Average OpenAI run</th><td>{r.average_seconds ? `${r.average_seconds} s` : "None yet"}</td></tr>
          <tr><th scope="row">Tokens</th><td>{r.tokens.toLocaleString("en")}</td></tr><tr className="profit"><th scope="row">Estimated cost</th><td>${r.cost.toFixed(2)}</td></tr></tbody></table>
        <h2>Tools</h2>
        <table className="rows plain"><thead><tr><th>Tool</th><th>Used</th><th>Errors</th><th>Average</th></tr></thead>
          <tbody>{d.tools.map((t: any) => <tr key={t.tool}><td>{TOOLS[t.tool]}</td><td>{t.calls}</td><td>{t.errors}</td><td>{t.seconds} s</td></tr>)}</tbody></table>
      </aside>
    </div>
  </>;
}
