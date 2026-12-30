/** One tender: read the full document, start the agent, or open an earlier analysis. */
import { useData, type Settings, type Tender } from "./api";
import { both, day, list, sar, t } from "./i18n";
import { RunLine } from "./History";
import { Analyse, Loading, Note, Problem, Steps, Title } from "./ui";

export default function TenderPage({ id, settings }: { id: string; settings: Settings | null }) {
  const { data: x, error } = useData<Tender>(`/tenders/${id}`);
  if (!x) return error ? <Problem text={error} /> : <Loading />;
  const facts = [both(x, "agency"), x.value && sar(x.value), x.closing && t("closes {date}", { date: day(x.closing) })].filter(Boolean) as string[];
  return <>
    <Steps now={1} />
    <Title note={list(facts)}>{both(x, "title")}</Title>
    <div className="two">
      <section className="card"><h2>{t("The full document")}</h2><pre className="paper" dir="ltr" lang="en">{x.document}</pre></section>
      <aside>
        <section className="card">
          <h2>{x.runs.length ? t("Check it again") : t("Let the agent check it")}</h2>
          <p>{t("The agent reads this document, checks our people, papers and costs, and gives advice. It takes about a minute.")}</p>
          <div className="wide"><Analyse tender={x.id} settings={settings} /></div>
          {settings && !settings.live_ready && <Note>{t("There is no OpenAI key, so simple built-in rules do the thinking. The tools, the checks and the record are real.")}</Note>}
          {settings?.live_ready && <p className="quiet">{t("The AI model {model} does the thinking.", { model: settings.model })}</p>}
        </section>
        {x.runs.length > 0 && <section className="card"><h2>{t("Earlier analyses")}</h2><ul className="lines">{x.runs.map((r) => <RunLine key={r.id} run={r} />)}</ul></section>}
      </aside>
    </div>
  </>;
}
