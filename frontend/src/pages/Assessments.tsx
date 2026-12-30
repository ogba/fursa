import { useState } from "react";
import { useData, type Role } from "../api";
import { Arabic, Loading, open, Problem, Status, Title, Verdict } from "../parts";
import { STATUSES, time } from "../words";

export default function Assessments({ role }: { role: Role }) {
  const [status, setStatus] = useState(role === "manager" ? "pending" : "");
  const { data, error } = useData<any[]>(`/assessments?status=${status}`);
  return <>
    <Title note="Every version is kept, with the data it was based on.">Assessments</Title>
    <div className="filters"><label>Status<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option>
      {Object.entries(STATUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label></div>
    <Problem text={error} />
    {!data ? <Loading /> : !data.length ? <p className="empty">Nothing here. {status ? "Choose “All” to see the rest." : "Open a tender to start one."}</p> :
      <table className="rows"><thead><tr><th>Tender</th><th>Recommendation</th><th>Status</th><th>Made by</th><th>Started</th></tr></thead>
        <tbody>{data.map((r) => <tr key={r.id} {...open(`/assessments/${r.id}`)}>
          <td><a href={`#/assessments/${r.id}`}><Arabic>{r.title}</Arabic></a><small>Version {r.version}{r.changed && ", with changes"}{r.sample && " · sample"}</small></td>
          <td><Verdict is={r.decision} /></td><td><Status is={r.status} /></td><td>{r.mode === "live" ? "OpenAI" : "Offline rules"}</td><td className="nowrap">{time(r.created_at)}</td></tr>)}</tbody></table>}
  </>;
}
