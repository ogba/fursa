import { useState } from "react";
import { list, num, own, pct, t, time, tx, type Text } from "../i18n";
import type { Event } from "../lib/facts";
import { checkRows } from "../lib/journey";
import { Empty, Own, StateIcon, Status, Verdict } from "../ui";
import * as words from "../words";
import StartButton from "./StartButton";
import type { View } from "./Workspace";

const TOOLS: Record<string, Text> = {
  read_tender: "Read the tender", predict_fit: "Checked the business sector", search_regulations: "Searched the law", check_certifications: "Checked our certificates",
  check_team: "Checked our team", check_experience: "Checked our past projects", find_partners: "Looked for a partner",
  calculate_finances: "Calculated costs and profit", compare_delivery_options: "Compared ways to deliver",
};
export const toolName = (id: string) => (TOOLS[id] ? t(TOOLS[id]) : id);

export default function History({ run, events, tender, app }: View) {
  const [technical, setTechnical] = useState(false);
  if (!run) return <Empty title={t("Nothing has happened yet")}><p>{t("Every check and decision will be listed here.")}</p></Empty>;
  const did: Record<string, string> = { approve: t("Agreed with the recommendation"), reject: t("Rejected"), investigate: t("Asked for more investigation") };
  return <div className="two">
    <section className="card"><div className="between"><h2>{t("Everything that happened")}</h2>
      <label className="tick"><input type="checkbox" checked={technical} onChange={(e) => setTechnical(e.target.checked)} />{t("Show technical details")}</label></div>
      <Log events={events} technical={technical} />
      <p className="quiet">{run.mode === "live" ? t("Prepared by the AI model and checked by fixed rules.") : t("Prepared by the built-in rules, without an AI model.")}</p>
      {technical && <p className="quiet">{run.mode === "live" ? t("OpenAI calls: {a}. Tokens: {b}. Estimated cost: ${c}. Time: {d} s.", { a: run.usage.calls ?? 0, b: num((run.usage.input ?? 0) + (run.usage.output ?? 0)), c: run.cost.toFixed(3), d: run.seconds })
        : t("Built-in rules. No OpenAI calls. Time: {d} s.", { d: run.seconds })}</p>}
    </section>
    <aside>
      <section className="card"><h2>{t("Manager decisions")}</h2>{!run.decisions.length ? <p className="quiet">{t("No decision yet.")}</p> : <ul className="activity">{run.decisions.map((d: any, i: number) => <li key={i}><b>{did[d.action]}</b>{d.note && <span dir="auto">{d.note}</span>}<small>{time(d.at)}</small></li>)}</ul>}</section>
      <section className="card"><h2>{t("All versions")}</h2><ul className="activity">{[...run.versions].reverse().map((v: any) => <li key={v.id}>
        <a href={`#/tenders/${tender.ref}/summary?v=${v.id}`} aria-current={v.id === run.id ? "true" : undefined}>{t("Version {n}", { n: v.version })}</a>{v.id === run.id && ` (${t("this one")})`} <Verdict is={v.decision} /> <Status is={v.status} advice={v.decision} />
        <small>{time(v.created_at)}{v.changed && ` · ${t("what-if test")}`}</small></li>)}</ul><StartButton body={{ ref: tender.ref, scenario: run.scenario }} app={app} label="Analyze again" again /></section>
      {run.result && <section className="card"><h2>{t("Report")}</h2><p><a className="button" href={`#/reports/${run.id}`}>{t("Open the report")}</a></p></section>}
    </aside>
  </div>;
}

/** What a check found, in one plain line. */
function found(tool: string, asked: any, r: any): string {
  if (r.error) return r.error;
  switch (tool) {
    case "read_tender": return t("Requirements found: {n}", { n: r.requirement_ids.length });
    case "predict_fit": return t("Similarity with our sector: {n}. This is not the chance of winning.", { n: pct(Math.round(r.fit_with_our_sectors * 100)) });
    case "search_regulations": return r.articles.map((a: any) => words.article(a.source)).slice(0, 3).join(" · ");
    case "check_certifications": case "check_team": case "check_experience":
      return checkRows({ tool, requirement: asked.requirement_id, asked, found: r }).map((x) => `${own(x.need)} (${own(x.have)})`).join(" · ");
    case "find_partners": return r.partners.length ? t("Partners with this ability: {names}", { names: list(r.partners.map((p: any) => p.name)) }) : t("No partner has all of this.");
    case "calculate_finances": return t("Margin {margin}, minimum {minimum}", { margin: pct(r.margin_pct), minimum: pct(r.minimum_margin_pct) });
    case "compare_delivery_options": return r.options.map((o: any) => `${tx(o.delivery_name)}: ${pct(o.margin_pct)}`).join(" · ");
    default: return "";
  }
}

export function Log({ events, technical = false }: { events: Event[]; technical?: boolean }) {
  const results = new Map(events.filter((e) => e.kind === "tool_result").map((e) => [e.call, e]));
  const called = new Set(events.filter((e) => e.kind === "tool_call").map((e) => e.call));
  const did: Record<string, string> = { approve: t("The manager agreed with the recommendation"), reject: t("The manager rejected"), investigate: t("The manager asked for more investigation") };
  return <ol className="log">{events.map((e, i) => {
    if (e.kind === "tool_call") { const r = results.get(e.call); return <li key={i}><StateIcon state={!r ? "active" : !r.ok || r.result.met === false ? "attention" : "done"} /><div>
      <b>{toolName(e.tool)}{e.args.requirement_id && ` (${e.args.requirement_id})`}</b>{r && <p>{found(e.tool, e.args, r.result)}</p>}
      {technical && <details><summary>{t("Data")}{r && ` · ${r.seconds} s`}</summary><p dir="auto">{e.why}</p><pre dir="ltr">{JSON.stringify({ asked: e.args, answer: r?.result }, null, 2)}</pre></details>}</div></li>; }
    if (e.kind === "tool_result" && !called.has(e.call)) return <li key={i}><StateIcon state="attention" /><div><b>{t("A check was not set up correctly, and was tried again")}</b>{technical && <p>{e.result.error}</p>}</div></li>;
    if (e.kind === "returned") return <li key={i}><StateIcon state="attention" /><div><b>{t("The recommendation needs correction")}</b><ul>{e.problems.map((p: string) => <li key={p}>{p}</li>)}</ul></div></li>;
    if (e.kind === "recommendation") return <li key={i}><StateIcon state="done" /><div><b>{t("The recommendation matches the evidence")}</b><p>{words.decision(e.result.decision)}</p></div></li>;
    if (e.kind === "failed") return <li key={i}><StateIcon state="failed" /><div><b>{t("The analysis stopped")}</b><p>{tx(e.message)}</p></div></li>;
    if (e.kind === "resumed") return <li key={i}><StateIcon state="done" /><div><b>{t("Continued from the last saved step")}</b></div></li>;
    if (e.kind === "decision") return <li key={i}><StateIcon state={e.action === "reject" ? "failed" : "done"} /><div><b>{did[e.action]}</b>{e.note && <p><Own>{e.note}</Own></p>}</div></li>;
    return null;
  })}</ol>;
}
