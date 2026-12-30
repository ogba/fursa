import { list, t } from "../i18n";
import type { Facts } from "../lib/facts";
import { checkRows, partnerVerdict } from "../lib/journey";
import { Answer, Empty, Own, StateBadge, StateIcon } from "../ui";
import Documents from "./Documents";
import StartButton from "./StartButton";
import type { View } from "./Workspace";

export default function Readiness(view: View & { setTender: (x: any) => void }) {
  const { tender, run, round, app } = view;
  const needs = run ? run.requirements : tender.requirements, result = round.result;
  if (!needs.length) return <><Empty title={t("The requirements are missing")}>
    <p>{t("We only have the public listing. Add the tender document, or ask the agency the questions in the recommendation.")}</p></Empty><Documents {...view} /></>;
  const gaps = (result?.requirements ?? []).filter((a: any) => a.status !== "met");
  return <>
    <section className="card"><h2>{t("What the tender needs and what we have")}</h2>
      <NeedsTable needs={needs} answers={result?.requirements ?? []} facts={round.facts} />
      {!run && <StartButton body={{ ref: tender.ref }} app={app} label="Check our readiness" />}</section>
    {gaps.map((a: any) => <Gap key={a.id} answer={a} text={needs.find((q: any) => q.id === a.id)?.text} facts={round.facts} partner={result.partner} />)}
    {result && !gaps.length && <p className="notice good"><StateIcon state="done" /><span>{t("There are no gaps. We meet every mandatory requirement ourselves.")}</span></p>}
    <Documents {...view} />
  </>;
}

export function NeedsTable({ needs, answers, facts }: { needs: any[]; answers: any[]; facts: Facts }) {
  return <table className="rows"><thead><tr><th>{t("Requirement")}</th><th>{t("Needed")}</th><th>{t("We have")}</th><th>{t("Status")}</th></tr></thead>
    <tbody>{needs.map((q) => {
      const rows = facts.checks.filter((c) => c.requirement === q.id).flatMap(checkRows), a = answers.find((x) => x.id === q.id);
      const cell = (pick: "need" | "have") => rows.length ? <ul className="cells">{rows.map((r, i) => <li key={i} className={pick === "have" && !r.ok ? "short" : ""}><Own>{r[pick]}</Own></li>)}</ul> : <span className="quiet">{t("Not checked")}</span>;
      return <tr key={q.id}><td data-label={t("Requirement")}><b><Own>{q.id}.</Own></b> <span dir="auto">{q.text}</span></td><td data-label={t("Needed")}>{cell("need")}</td><td data-label={t("We have")}>{cell("have")}</td>
        <td data-label={t("Status")}>{a ? <Answer is={a.status} /> : rows.length ? <StateBadge state={rows.every((r) => r.ok) ? "done" : "attention"} /> : <StateBadge state="pending" />}</td></tr>;
    })}</tbody></table>;
}

function Gap({ answer, text, facts, partner }: { answer: any; text: string; facts: Facts; partner: any }) {
  const missing = facts.checks.filter((c) => c.requirement === answer.id).flatMap(checkRows).filter((r) => !r.ok);
  const search = facts.partners.get(answer.id);
  const covered = answer.status === "met_by_partner", unclear = answer.status === "unclear";
  return <section className="card gap"><h2>{t("Gap in {id}", { id: answer.id })} <Answer is={answer.status} /></h2>
    <dl>
      <dt>{t("What is missing")}</dt><dd>{unclear ? <><span dir="auto">{text}</span><br />{t("This text is not clear enough to check.")}</> : list(missing.map((m) => `${m.need} (${m.have})`))}</dd>
      <dt>{t("Why it matters")}</dt><dd>{t("The tender lists this as mandatory. A bid that misses it can be excluded.")}</dd>
      <dt>{t("Can a partner help?")}</dt><dd>{!search ? t("No partner search was done for this.") : !search.partners.length ? t("No partner has this.")
        : <ul className="why">{search.partners.map((p: any) => <li key={p.partner_id}><StateIcon state={p.usable ? "done" : "failed"} /><span><b><Own>{p.name}</Own></b>: {partnerVerdict(p, search)}</span></li>)}</ul>}</dd>
      <dt>{t("What to do")}</dt><dd>{covered && partner ? t("Agree terms with {name}, and ask the agency for written approval.", { name: partner.name })
        : unclear ? t("Ask the agency what this means.") : t("Don't bid on this tender. Decide if this ability is worth building for later.")}</dd>
    </dl></section>;
}
