/** One tender: read the real document, start the agent, or open an earlier analysis. */
import { useData, type Settings, type Tender } from "../lib/api";
import { both, day, sar, t } from "../lib/i18n";
import { Paper } from "../parts/Paper";
import { Analyse, Left, Loading, Problem, RunLine, Steps, Title } from "../parts/ui";

export default function TenderPage({ id, settings }: { id: string; settings: Settings | null }) {
  const { data: x, error } = useData<Tender>(`/tenders/${id}`);
  if (!x) return error ? <Problem text={error} /> : <Loading />;
  return (
    <>
      <Steps now={1} />
      <Title
        logo={x}
        note={
          <>
            {both(x, "agency")} ·{" "}
            {x.reference ? (
              <bdi>{t("Reference {n}", { n: x.reference })}</bdi>
            ) : x.source ? (
              t("Public document")
            ) : (
              t("Your file")
            )}
            {x.source && (
              <>
                {" "}
                ·{" "}
                <a href={x.source} target="_blank" rel="noreferrer">
                  {t("See it on their website")}
                </a>
              </>
            )}
          </>
        }
      >
        {both(x, "title")}
      </Title>
      <dl className="strip">
        <div>
          <dt>{t("Value")}</dt>
          <dd>{x.value ? sar(x.value) : t("We name the price")}</dd>
        </div>
        {x.months && (
          <div>
            <dt>{t("Contract length")}</dt>
            <dd>{t("{n} months", { n: x.months })}</dd>
          </div>
        )}
        <div>
          <dt>{t("Requirements")}</dt>
          <dd>{x.requirements.length || t("The agent finds them")}</dd>
        </div>
        {x.issued && (
          <div>
            <dt>{t("Published")}</dt>
            <dd>{day(x.issued)}</dd>
          </div>
        )}
        <div>
          <dt>{t("Closes")}</dt>
          <dd>
            {x.closing ? (
              <>
                {day(x.closing)} <Left until={x.closing} />
              </>
            ) : (
              t("Not written")
            )}
          </dd>
        </div>
      </dl>
      <div className="reading">
        <aside>
          <section className="call">
            <h2>{x.runs.length ? t("Check it again") : t("Let the agent check it")}</h2>
            <p>
              {t("The agent reads this document, then checks our people, certificates and costs.")}{" "}
              {t("It takes under a minute, and you see every step.")}
            </p>
            <Analyse tender={x.id} settings={settings} />
            {settings && (
              <small>
                {settings.live_ready
                  ? t("The AI model {model} does the thinking.", { model: settings.model })
                  : t(
                      "There is no OpenAI key, so simple built-in rules do the thinking. The tools, the checks and the record are real.",
                    )}
              </small>
            )}
          </section>
          {x.runs.length > 0 && (
            <section className="card">
              <h2>{t("Earlier analyses")}</h2>
              <ul className="lines">
                {x.runs.map((r) => (
                  <RunLine key={r.id} run={r} />
                ))}
              </ul>
            </section>
          )}
        </aside>
        <Paper tender={x} />
      </div>
    </>
  );
}
