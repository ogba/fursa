import { useData } from "../api";
import { t, time } from "../i18n";
import type { App } from "../main";
import { Agency, Empty, Loading, Note, Problem, TenderName, Title, Verdict } from "../ui";
import * as words from "../words";
import { link } from "./Overview";

export default function Pending({ app }: { app: App }) {
  const { data, error } = useData<any[]>("/assessments?status=pending");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const manager = app.role === "manager";
  return <>
    <Title note={t("Recommendations that need a manager's decision.")}>{t("Pending decisions")}</Title>
    {!manager && data.length > 0 && <Note>{t("Only the manager can decide.")} <button className="link" onClick={() => app.setRole("manager")}>{t("Switch to the manager view")}</button></Note>}
    {!data.length ? <Empty title={t("No decision is waiting")}><p>{t("When an analyst sends a recommendation, it appears here.")}</p></Empty>
      : <div className="stack">{data.map((r) => <article key={r.id} className="card waitcard"><div><h2><TenderName of={r} /></h2><p className="quiet"><Agency of={r} /> · {time(r.created_at)}{r.changed && ` · ${t("what-if test")}`}{r.sample && ` · ${t("sample")}`}</p>
        <p><Verdict is={r.decision} /> <span>{words.meaning(r.decision)}</span></p></div>
        <a className={`button ${manager ? "main" : ""}`} href={link(r)}>{manager ? t("Review and decide") : t("Open")}</a></article>)}</div>}
  </>;
}
