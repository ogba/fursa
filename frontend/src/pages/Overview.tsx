import { ArrowRight } from "lucide-react";
import { useData } from "../api";
import { FiveSteps } from "../Intro";
import { day, num, sar, t, time } from "../i18n";
import type { App } from "../main";
import { Agency, Empty, Loading, Problem, Status, TenderName, Title, Verdict } from "../ui";

export default function Overview({ app }: { app: App }) {
  const { data: d, error } = useData("/dashboard");
  const { data } = useData<any[]>("/assessments");
  if (!d || !data) return error ? <Problem text={error} /> : <Loading />;
  const real = data.filter((r) => !r.changed), runs = newestOnly(real);  // what-if tests are not real work
  const count = (status: string) => d.statuses[status] ?? 0;
  const forMe = app.role === "manager" ? real.filter((r) => r.status === "pending") : runs.filter((r) => ["draft", "failed", "interrupted"].includes(r.status));
  const open = runs.find((r) => ["draft", "running", "failed", "interrupted"].includes(r.status));
  const todo: Record<string, string> = { pending: t("Read it and decide"), draft: t("Read it and send it to the manager"), failed: t("Continue the analysis"), interrupted: t("Continue the analysis") };
  return <>
    <Title note={t("Fursa reads the tender, checks our company, the law and the profit, and explains its advice.")}
      side={<><a className="button main" href="#/tenders">{t("Explore tenders")}</a>{open && <a className="button" href={link(open)}>{t("Continue evaluation")}</a>}</>}>
      {t("Find the right government tenders and decide whether to bid.")}</Title>

    <div className="tiles">
      <a href="#/tenders?all"><b>{num(d.tenders.total)}</b>{t("tenders available")}<small>{t("Latest: {date}", { date: day(d.tenders.newest) })}</small></a>
      <a href="#/tenders"><b>{num(d.tenders.match)}</b>{t("match our work")}</a>
      <a href="#/evaluations"><b>{num(count("running") + count("draft") + count("failed") + count("interrupted") + count("questions"))}</b>{t("evaluations in progress")}</a>
      <a href="#/pending"><b>{num(count("pending"))}</b>{t("waiting for the manager")}</a>
      <a href="#/evaluations?approved"><b>{num(count("approved"))}</b>{t("tenders approved to bid")}<small>{sar(d.approved_value)}</small></a>
      <a href="#/evaluations?rejected"><b>{num(count("rejected"))}</b>{t("tenders we will not bid on")}</a>
    </div>

    <div className="two">
      <section className="card"><h2>{t("Needs your attention")}</h2>
        {!forMe.length ? <p className="quiet">{app.role === "manager" ? t("No decision is waiting for you.") : t("Nothing is waiting for you. Explore tenders to find the next one.")}</p>
          : <ul className="tasks">{forMe.slice(0, 5).map((r) => <li key={r.id}><a href={link(r)}><div><b><TenderName of={r} /></b><small><Agency of={r} /></small></div><span>{todo[r.status]} <ArrowRight size={15} aria-hidden className="turn" /></span></a></li>)}</ul>}
        <h2>{t("Recent evaluations")}</h2>
        {!runs.length ? <Empty title={t("No evaluations yet")}><p>{t("Choose a tender and press “Analyze this tender”.")}</p></Empty>
          : <ul className="tasks">{runs.slice(0, 5).map((r) => <li key={r.id}><a href={link(r)}><div><b><TenderName of={r} /></b><small>{time(r.created_at)}{r.sample && ` · ${t("sample")}`}</small></div><span><Verdict is={r.decision} /> <Status is={r.status} advice={r.decision} /></span></a></li>)}</ul>}
      </section>
      <aside className="card"><h2>{t("How it works")}</h2><FiveSteps /><a href="#/demo">{t("Try a guided example")}</a></aside>
    </div>
  </>;
}

/** The list is newest first, so the first one of each tender is its newest version. */
export const newestOnly = (runs: any[]) => runs.filter((r, i) => runs.findIndex((x) => x.ref === r.ref) === i);

export const link = (r: { ref: string; id: string }) => `#/tenders/${r.ref}/summary?v=${r.id}`;
