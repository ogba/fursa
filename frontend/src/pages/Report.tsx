import { Download, Printer } from "lucide-react";
import { CostChart, MarginChart } from "../Charts";
import { useData, useRun } from "../api";
import { day, t, time, tx } from "../i18n";
import { buildRounds, stepLabel } from "../lib/journey";
import type { App } from "../main";
import { CostTable } from "../tender/Finances";
import { NeedsTable } from "../tender/Readiness";
import { TestNote } from "../tender/Workspace";
import { Decision, Lines, NextSteps } from "../tender/Summary";
import { Agency, Empty, Loading, NotFound, Note, Own, Problem, StateIcon, Status, TenderName, Title, Verdict } from "../ui";
import * as words from "../words";

export function Reports() {
  const { data, error } = useData<any[]>("/assessments");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const done = (r: any) => ["approved", "rejected"].includes(r.status);
  const rows = data.filter((r) => r.decision && r.status !== "running").sort((a, b) => Number(done(b)) - Number(done(a)));
  return <>
    <Title note={t("One document for each evaluation: the decision, the reasons and the evidence.")}>{t("Reports")}</Title>
    {!rows.length ? <Empty title={t("No reports yet")}><p>{t("A report is ready as soon as an analysis is finished.")}</p></Empty>
      : <table className="rows"><thead><tr><th>{t("Tender")}</th><th>{t("Recommendation")}</th><th>{t("Decision")}</th><th>{t("Date")}</th><th><span className="sr">{t("Open")}</span></th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}><td data-label={t("Tender")}><a className="strong" href={`#/reports/${r.id}`}><TenderName of={r} /></a><small>{t("Version {n}", { n: r.version })}{r.changed && ` · ${t("what-if test")}`}{r.sample && ` · ${t("sample")}`}</small></td>
          <td data-label={t("Recommendation")}><Verdict is={r.decision} /></td><td data-label={t("Decision")}>{done(r) ? <Status is={r.status} advice={r.decision} /> : <span className="quiet">{t("Draft: no decision yet")}</span>}</td><td data-label={t("Date")} className="nowrap">{day(r.created_at)}</td>
          <td><a className="button small" href={`#/reports/${r.id}`}>{done(r) ? t("Open the report") : t("Open the draft")}</a></td></tr>)}</tbody></table>}
  </>;
}

export default function Report({ id, app }: { id: string; app: App }) {
  const { run, events, loaded, error } = useRun(id);
  if (!run || !loaded) return error ? <NotFound text={error} /> : <Loading />;
  const r = run.result;
  if (!r) return <Empty title={t("The report is not ready")}><p>{t("A report is ready as soon as an analysis is finished.")}</p></Empty>;
  const round = buildRounds(run, events, app.goodFit).at(-1)!, decided = ["approved", "rejected"].includes(run.status);
  const did: Record<string, string> = { approve: t("The manager agreed with the recommendation"), reject: t("The manager rejected"), investigate: t("The manager asked for more investigation") };
  return <article className="report">
    <Title crumbs={[[t("Reports"), "#/reports"]]} note={<><p><Agency of={run} /></p><p className="facts"><span>{t("Number {ref}", { ref: run.ref })}</span><span>{t("Published {date}", { date: day(run.published) })}</span><span>{t("Version {n}", { n: run.version })}</span></p></>}
      side={<div className="noprint buttons"><button className="main" onClick={() => print()}><Printer size={16} aria-hidden /> {t("Print or save as PDF")}</button>
        <a className="button" href={`/api/assessments/${id}/report`} download={`fursa-${run.ref}-v${run.version}.html`}><Download size={16} aria-hidden /> {t("Download (English)")}</a></div>}><TenderName of={run} /></Title>
    <TestNote run={run} />
    <section className="card"><h2>{t("Manager decision")}</h2>{decided ? <p><Status is={run.status} advice={r.decision} /></p> : <Note tone="warn">{t("This is a draft. The manager has not decided yet.")}</Note>}
      {run.decisions.length > 0 && <ul className="lines">{run.decisions.map((d: any) => <li key={d.at}><b>{did[d.action]}</b> · {time(d.at)}{d.note && <>. <Own>{d.note}</Own></>}</li>)}</ul>}
      <p className="quiet">{t("This is an internal decision. Fursa does not send bids to Etimad.")}</p></section>
    <Decision result={r} law={run.law} requirements={run.requirements} round={round} />
    {run.requirements.length > 0 && <section className="card"><h2>{t("Requirements and readiness")}</h2><NeedsTable needs={run.requirements} answers={r.requirements} facts={round.facts} /></section>}
    <section className="card"><h2>{t("Regulations")}</h2><p>{words.law(run.law)}</p>{r.citations.map((c: any) => <figure key={c.article_id + c.quote}><blockquote dir="auto" lang="ar">{c.quote}</blockquote>
      <figcaption><Own>{tx(run.articles[c.article_id].name)}</Own> · {t("Article {n}", { n: run.articles[c.article_id].number })}</figcaption></figure>)}</section>
    {r.finance && <section className="card"><h2>{t("Finances")}</h2><div className="pair"><CostTable money={r.finance} /><div><CostChart money={r.finance} /><MarginChart options={round.facts.options.length ? round.facts.options : [r.finance]} chosen={r.finance.finance_id} /></div></div></section>}
    <section className="card"><h2>{t("Workflow")}</h2><ul className="reportsteps">{round.steps.map((s) => <li key={s.id}><StateIcon state={s.state} /><b>{s.title}</b><span>{s.line || stepLabel(s)}</span></li>)}</ul></section>
    <div className="pair"><section className="card"><h2>{t("Key risks")}</h2><Lines items={r.risks} none={t("No risk was noted.")} /></section><NextSteps run={run} /></div>
    {r.questions.length > 0 && <section className="card"><h2>{t("Questions for the agency")}</h2><Lines items={r.questions} /></section>}
  </article>;
}
