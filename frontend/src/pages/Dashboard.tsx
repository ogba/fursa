import { useData, type Role } from "../api";
import { Arabic, Loading, open, Problem, Title } from "../parts";
import { day, percent, sar, time } from "../words";

export default function Dashboard({ role }: { role: Role }) {
  const { data: d, error } = useData("/dashboard");
  if (!d) return error ? <Problem text={error} /> : <Loading />;
  const waiting = d.statuses.pending ?? 0;
  return <>
    <Title note={`Latest listing: ${day(d.tenders.newest)}`}>Which tenders deserve our time?</Title>
    <div className="figures">
      <a href="#/tenders/"><b>{d.tenders.total.toLocaleString("en")}</b> real tenders</a>
      <a href="#/tenders?match"><b>{d.tenders.match.toLocaleString("en")}</b> look like our work</a>
      <a href="#/tenders?hidden"><b>{d.tenders.hidden}</b> of those are filed under another sector</a>
      <a href="#/assessments/"><b>{waiting}</b> waiting for {role === "manager" ? "your" : "the manager's"} decision</a>
    </div>
    <div className="two">
      <section>
        <h2>Newest tenders that fit us</h2>
        <table className="rows"><thead><tr><th>Tender</th><th>Fit</th><th>Published</th></tr></thead>
          <tbody>{d.recent.map((t: any) => <tr key={t.ref} {...open(`/tenders/${t.ref}`)}>
            <td><a href={`#/tenders/${t.ref}`}><Arabic>{t.title}</Arabic></a><small><Arabic>{t.agency}</Arabic></small></td>
            <td>{percent(t.fit)}</td><td className="nowrap">{day(t.published)}</td></tr>)}</tbody></table>
      </section>
      <aside>
        <h2>Recommendations so far</h2>
        <table className="money"><tbody>
          {d.decisions.map((x: any) => <tr key={x.id}><th scope="row">{x.name}</th><td>{x.count}</td></tr>)}
          <tr className="profit"><th scope="row">Approved contract value</th><td>{sar(d.approved_value)}</td></tr>
        </tbody></table>
        <h2>Recent activity</h2>
        <ul className="activity">{d.activity.map((a: any, i: number) => <li key={i}><b>{a.who}</b> {a.what}<small>{time(a.at)}{a.simulated && " · sample"}</small></li>)}</ul>
      </aside>
    </div>
  </>;
}
