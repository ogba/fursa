import { api, useAction, useData, type Role } from "../api";
import { Arabic, Loading, Problem, Source, Status, Title, Verdict } from "../parts";
import StartButtons from "../StartButtons";
import { day, percent, sector, time } from "../words";

export default function Tender({ id, role, live }: { id: string; role: Role; live: boolean }) {
  const { data: t, error, setData } = useData(`/tenders/${id}`);
  const upload = useAction();
  if (!t) return error ? <Problem text={error} /> : <Loading />;

  function send(file?: File) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    upload.run(async () => setData(await api(`/tenders/${id}/documents`, "POST", form)));
  }

  return <>
    <Title note={<Arabic>{t.agency}</Arabic>}><Arabic>{t.title}</Arabic></Title>
    <div className="two">
      <section>
        <h2>Documents</h2>
        {!t.documents.length && <p>The public listing has no documents. You can add one, or let the agent work out what to ask.</p>}
        {t.documents.map((d: any, i: number) => <article key={i} className="paper"><Source of={d.source} /> <b><Arabic>{d.title}</Arabic></b><pre dir="auto">{d.text}</pre></article>)}
        {role === "analyst" && <label className="upload">Add a document (PDF or text)
          <input type="file" accept=".pdf,.txt,.md" disabled={upload.busy} onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }} /></label>}
        <Problem text={upload.error} />
      </section>
      <aside>
        <h2>Should we bid?</h2>
        <StartButtons body={{ ref: id }} role={role} live={live} />
        <h2>The listing</h2>
        <Source of="real" />
        <table className="money"><tbody>
          <tr><th scope="row">Number</th><td>{t.ref}</td></tr><tr><th scope="row">Published</th><td>{day(t.published)}</td></tr>
          <tr><th scope="row">Type</th><td><Arabic>{t.type}</Arabic></td></tr><tr><th scope="row">Agency chose</th><td>{sector(t.sector)}</td></tr>
          <tr><th scope="row">Law that applies</th><td>{t.law}</td></tr></tbody></table>
        <h2>What the model thinks</h2>
        <table className="money"><tbody>{Object.entries<number>(t.predicted).sort((a, b) => b[1] - a[1]).map(([s, p]) => <tr key={s}><th scope="row">{sector(s)}</th><td>{percent(p)}</td></tr>)}
          <tr className="profit"><th scope="row">Fit with our company</th><td>{percent(t.fit)}</td></tr></tbody></table>
        {t.assessments.length > 0 && <><h2>Earlier assessments</h2><ul className="activity">{t.assessments.map((a: any) => <li key={a.id}>
          <a href={`#/assessments/${a.id}`}>Version {a.version}</a> <Verdict is={a.decision} /> <Status is={a.status} /><small>{time(a.created_at)}</small></li>)}</ul></>}
      </aside>
    </div>
  </>;
}
