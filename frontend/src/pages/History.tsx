/** Every analysis so far. Open one to see its result, or how the agent got there. */
import { useState } from "react";
import { api, useAction, useData, type Settings, type ShortRun } from "../lib/api";
import { both, t } from "../lib/i18n";
import { Analyse, Dialog, Loading, Logo, Problem, RunLine, Title } from "../parts/ui";

export default function History({ settings }: { settings: Settings | null }) {
  const { data, error, reload } = useData<(ShortRun & { title: string; agency: string; logo?: string })[]>("/runs");
  const [asking, setAsking] = useState(false);
  const clear = useAction();
  const tenders = [...new Set(data?.map((r) => r.tender_id))];
  return (
    <>
      <Title note={t("Every analysis is saved. Open the result, or see step by step how the agent got there.")}>
        {t("History")}
      </Title>
      <Problem text={error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && (
        <section className="card empty">
          <h2>{t("Nothing here yet")}</h2>
          <p>{t("Choose a tender and start the agent. It will appear here.")}</p>
          <a className="button main" href="#/">
            {t("Go to the tenders")}
          </a>
        </section>
      )}
      {tenders.map((id) => {
        const runs = data!.filter((r) => r.tender_id === id);
        return (
          <section key={id} className="card">
            <div className="between">
              <Logo of={runs[0]} size={40} />
              <div className="what">
                <h2>{both(runs[0], "title")}</h2>
                <small>{both(runs[0], "agency")}</small>
              </div>
              <Analyse tender={id} settings={settings} again />
            </div>
            <ul className="lines">
              {runs.map((r) => (
                <RunLine key={r.id} run={r} />
              ))}
            </ul>
          </section>
        );
      })}
      {tenders.length > 0 && (
        <button className="link" onClick={() => setAsking(true)}>
          {t("Delete everything and start fresh")}
        </button>
      )}
      {asking && (
        <Dialog title={t("Start fresh?")} close={() => setAsking(false)}>
          <p>{t("This deletes all analyses and your own files, and puts the company back as it was.")}</p>
          <Problem text={clear.error} />
          <div className="buttons">
            <button
              className="danger"
              disabled={clear.busy}
              onClick={() =>
                clear.run(async () => {
                  await api("/reset", "POST");
                  setAsking(false);
                  reload();
                })
              }
            >
              {t("Delete everything")}
            </button>
            <button onClick={() => setAsking(false)}>{t("Cancel")}</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
