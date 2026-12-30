import { api, useAction, useData } from "../api";
import { t, time, tx } from "../i18n";
import type { App } from "../main";
import StartButton from "../tender/StartButton";
import { Agency, Loading, Note, Problem, Status, TenderName, Title, Verdict } from "../ui";
import { link } from "./Overview";

export default function Demo({ app }: { app: App }) {
  const { data, error, reload } = useData<any[]>("/scenarios");
  const reset = useAction();
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const start = () => confirm(t("Delete all evaluations and changes, and start fresh? Recordings are kept.")) && reset.run(async () => { await api("/demo/reset", "POST"); reload(); });
  return <>
    <Title note={t("Five real tenders with simulated requirement documents. Each one ends in a different answer. The checks run when you press the button.")}
      side={<button disabled={reset.busy} onClick={start}>{reset.busy ? t("Resetting…") : t("Reset the demo")}</button>}>{t("Guided demo")}</Title>
    <Problem text={reset.error} />
    {!app.live && <Note>{t("No AI model is connected, so Fursa uses its built-in rules. Everything still works.")} <a href="#/settings">{t("Settings")}</a></Note>}
    <ol className="stories">{data.map((s, i) => <li key={s.id} className="card">
      <span className="round">{i + 1}</span>
      <div><h2>{tx(s.name)}</h2><p>{tx(s.problem)}</p><p className="quiet"><b>{t("Watch for")}:</b> {tx(s.show)}</p>
        <p className="quiet"><a href={`#/tenders/${s.ref}`}>{app.lang === "en" ? s.title_en : s.latest ? <TenderName of={s.latest} /> : t("Open the tender")}</a>{app.lang === "en" ? ` · ${s.agency_en}` : s.latest && <> · <Agency of={s.latest} /></>}</p>
        {s.latest && <p>{t("Last result")}: <a href={link(s.latest)}>{t("Version {n}", { n: s.latest.version })}</a> <Verdict is={s.latest.decision} /> <Status is={s.latest.status} advice={s.latest.decision} /></p>}</div>
      <div className="storyside"><StartButton body={{ ref: s.ref, scenario: s.id }} app={app} />
        {s.recording && <p><a href={`#/replay/${s.id}`}>{t("Watch it step by step")}</a><small>{t("Recorded {date}", { date: time(s.recording.recorded_at) })}</small></p>}</div>
    </li>)}</ol>
  </>;
}
