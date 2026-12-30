/** One place for everything about one tender. */
import { useEffect, useState } from "react";
import { api, useAction, useData, useRun } from "../api";
import { day, t } from "../i18n";
import type { Event } from "../lib/facts";
import { buildRounds, stages, type Round } from "../lib/journey";
import type { App } from "../main";
import { Agency, Empty, Loading, NotFound, Note, Problem, Source, StateIcon, Status, TenderName, Title, Verdict } from "../ui";
import * as words from "../words";
import Finances from "./Finances";
import History from "./History";
import Readiness from "./Readiness";
import Regulations from "./Regulations";
import StartButton from "./StartButton";
import Summary from "./Summary";
import WhatIf from "./WhatIf";
import Workflow from "./Workflow";

/** What each tab gets. */
export type View = { tender: any; run: any; events: Event[]; rounds: Round[]; round: Round; app: App; busy: boolean; send: (path: string, body?: object) => void; link: (tab: string) => string };

export default function Workspace({ id, tab, query, app, changed }: { id: string; tab: string; query: string; app: App; changed: () => void }) {
  const { data: tender, error, reload, setData } = useData(`/tenders/${id}`);
  const runs = tender?.assessments ?? [], real = runs.find((r: any) => !r.changed) ?? runs[0];  // a what-if test never opens by itself
  const runId = new URLSearchParams(query).get("v") || real?.id || "";
  if (!tender) return error ? <NotFound text={error} /> : <Loading />;
  return <Inside key={runId} runId={runId} tender={tender} setTender={setData} tab={tab || "summary"} app={app} changed={() => { changed(); reload(); }} />;
}

function Inside({ runId, tender, setTender, tab, app, changed }: { runId: string; tender: any; setTender: (x: any) => void; tab: string; app: App; changed: () => void }) {
  const { run, events, loaded, error, setRun } = useRun(runId);
  const action = useAction();
  const [seen, setSeen] = useState("");
  useEffect(() => { if (run && run.status !== seen) { if (seen) changed(); setSeen(run.status); } }, [run?.status]);  // keep the menu and the version list fresh
  if (runId && (!run || !loaded && run.status !== "running")) return error ? <NotFound text={error} /> : <Loading />;
  if (run && run.ref !== tender.ref) return <NotFound text={t("This version belongs to another tender.")} />;

  const subject = run ? { ...tender, ...run, published: run.published } : tender;
  const rounds = buildRounds(subject, events, app.goodFit);
  const round = rounds.at(-1)!;
  const link = (name: string) => `#/tenders/${tender.ref}/${name}${runId ? `?v=${runId}` : ""}`;
  const send = (path: string, body?: object) => action.run(async () => setRun(await api(`/assessments/${runId}/${path}`, "POST", body)));
  const view: View = { tender, run, events, rounds, round, app, busy: action.busy, send, link };
  const result = run?.status !== "running" ? run?.result : null;

  const tabs: [string, string, () => React.ReactNode][] = [
    ["summary", t("Summary"), () => <Summary {...view} setTender={setTender} />],
    ["workflow", t("Workflow"), () => <Workflow rounds={rounds} link={link} />],
    ["readiness", t("Requirements and readiness"), () => <Readiness {...view} setTender={setTender} />],
    ["regulations", t("Regulations"), () => <Regulations {...view} />],
    ["finances", t("Finances"), () => <Finances {...view} />],
    ["whatif", t("What if"), () => result ? <WhatIf {...view} /> : <Empty title={t("Analyze the tender first")}><p>{t("Then you can change something here, such as costs or people, and see how the answer changes.")}</p></Empty>],
    ["history", t("Activity and evidence"), () => <History {...view} />],
  ];
  const open = tabs.find(([key]) => key === tab) ?? tabs[0];

  return <>
    <Title crumbs={[[t("Explore tenders"), "#/tenders"]]}
      note={<><p><Agency of={tender} /></p><p className="facts"><span>{t("Number {ref}", { ref: tender.ref })}</span><span>{t("Published {date}", { date: day(tender.published) })}</span>
        <span>{words.sector(tender.sector)}</span>{run && <span>{t("Version {n}", { n: run.version })}</span>}{run?.sample && <span>{t("Sample")}</span>}</p></>}
      side={<><div className="tags">{run ? <Status is={run.status} advice={run.decision} /> : <span className="quiet">{t("Not analyzed yet")}</span>}{result && <Verdict is={result.decision} />}</div>{open[0] !== "summary" && <Next {...view} />}</>}>
      <TenderName of={tender} />
    </Title>
    <Problem text={action.error} />
    {run && <TestNote run={run} />}
    {run && <ol className="stages" aria-label={t("Progress")}>{stages(round.steps).map((s) => <li key={s.name} className={s.state}><StateIcon state={s.state} /><span>{s.name}</span></li>)}</ol>}
    <nav className="tabs" aria-label={t("About this tender")}>{tabs.map(([key, name]) => <a key={key} href={link(key)} aria-current={open[0] === key ? "page" : undefined}>{name}</a>)}</nav>
    <section className="tab" key={open[0]}>{open[2]()}</section>
  </>;
}

/** A what-if version must never look like a real answer. */
export function TestNote({ run }: { run: any }) {
  if (!run.changed) return null;
  const real = run.versions.findLast((v: any) => !v.changed);
  return <Note tone="warn"><b>{t("This is a what-if test, not a real answer.")}</b> {words.changes(run.changes, run.partner_names)}. {real && <a href={`#/tenders/${run.ref}/summary?v=${real.id}`}>{t("Open the real version")}</a>}</Note>;
}

/** The one thing to do next. */
function Next({ tender, run, app, busy, send, link }: View) {
  const { role, setRole } = app;
  const asAnalyst = <button onClick={() => setRole("analyst")}>{t("Switch to the analyst view")}</button>;
  if (!run) return role === "analyst" ? <StartButton body={{ ref: tender.ref }} app={app} /> : asAnalyst;
  if (run.status === "draft" && run.changed) return null;
  if (run.status === "draft") return role === "analyst" ? <button className="main" disabled={busy} onClick={() => send("submit")}>{t("Send to the manager")}</button> : asAnalyst;
  if (run.status === "pending") return role === "manager" ? <a className="button main" href={link("summary")} onClick={() => setTimeout(() => document.getElementById("decide")?.scrollIntoView({ behavior: "smooth" }), 50)}>{t("Make your decision")}</a>
    : <button onClick={() => setRole("manager")}>{t("Switch to the manager view")}</button>;
  if (run.status === "failed" || run.status === "interrupted") return role === "analyst" ? <button className="main" disabled={busy} onClick={() => send("continue")}>{t("Continue the analysis")}</button> : asAnalyst;
  if (run.status === "running") return null;
  return <a className="button main" href={`#/reports/${run.id}`}>{t("Open the report")}</a>;
}

/** Links from older versions of the app still work. */
export function OldLink({ id }: { id: string }) {
  const { data, error } = useData(id && `/assessments/${id}`);
  useEffect(() => { if (!id) location.replace("#/evaluations"); else if (data) location.replace(`#/tenders/${data.ref}/summary?v=${id}`); }, [id, data]);
  return error ? <NotFound text={error} /> : <Loading />;
}

export function Listing({ tender }: { tender: any }) {
  return <table className="facts-table"><tbody>
    <tr><th scope="row">{t("Source")}</th><td><Source of="real" /></td></tr>
    <tr><th scope="row">{t("Agency")}</th><td><Agency of={tender} /></td></tr>
    <tr><th scope="row">{t("Published")}</th><td>{day(tender.published)}</td></tr>
    <tr><th scope="row">{t("Closing date")}</th><td>{t("Not in the public list. Check it on Etimad.")}</td></tr>
    <tr><th scope="row">{t("Filed under")}</th><td>{words.sector(tender.sector)}</td></tr>
    <tr><th scope="row">{t("Law that applies")}</th><td>{words.law(tender.law)}</td></tr>
  </tbody></table>;
}
