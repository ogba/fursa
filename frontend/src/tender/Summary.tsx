import { AlertTriangle, ArrowRight, CircleHelp, FileText } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { pct, sar, t, tx, list } from "../i18n";
import { splitRounds, type Money } from "../lib/facts";
import type { Finding, Step } from "../lib/journey";
import { Loading, Note, Own, Problem, StateIcon } from "../ui";
import * as words from "../words";
import Documents from "./Documents";
import StartButton from "./StartButton";
import { Listing, type View } from "./Workspace";

export default function Summary(view: View & { setTender: (x: any) => void }) {
  const { tender, run, round, app } = view;
  if (!run) return <div className="two">
    <section>
      <div className="card hero"><h2>{t("Should we bid?")}</h2>
        <p>{t("Fursa reads the tender, compares it with our company, checks the law and the profit, and gives you a recommendation with its reasons.")}</p>
        {!tender.requirements.length && <Note tone="warn">{t("We only have the public listing for this tender. Add the requirements document for a full answer. Without it, Fursa will prepare questions for the agency.")}</Note>}
        <StartButton body={{ ref: tender.ref }} app={app} /></div>
      <Documents {...view} />
    </section>
    <aside className="card"><h2>{t("About the listing")}</h2><Listing tender={tender} /></aside>
  </div>;
  if (!run.result || run.status === "running" || run.status === "failed" || run.status === "interrupted") return <Working {...view} />;
  const r = run.result;
  return <div className="two">
    <div>
      <Decision result={r} law={run.law} requirements={run.requirements} round={round} />
      {view.rounds.length > 1 && <Updated {...view} />}
      <div className="card"><h2><AlertTriangle size={18} aria-hidden /> {t("Key risks")}</h2><Lines items={r.risks} none={t("No risk was noted.")} /></div>
      {r.questions.length > 0 && <div className="card"><h2><CircleHelp size={18} aria-hidden /> {t("Questions for the agency")}</h2><Lines items={r.questions} /></div>}
      <details className="card"><summary>{t("The written recommendation")}</summary><p className="quiet">{run.mode === "live" ? t("Prepared by the AI model and checked by fixed rules.") : t("Prepared by the built-in rules, without an AI model.")}</p>
        <blockquote dir="auto"><b>{words.agentSays(r.headline)}</b><br />{words.agentSays(r.summary)}</blockquote></details>
    </div>
    <aside>
      <Decide {...view} />
      <NextSteps run={run} />
      <div className="card"><h2>{t("Look closer")}</h2><ul className="links">
        {([["workflow", t("See every step")], ["readiness", t("Compare requirements with our company")], ["regulations", t("Read the law behind this")], ["finances", t("Check the numbers")]] as const)
          .map(([tab, name]) => <li key={tab}><a href={view.link(tab)}>{name} <ArrowRight size={15} aria-hidden className="turn" /></a></li>)}</ul></div>
    </aside>
  </div>;
}

/** The steps only count after the manager agrees. After a "no" there is nothing left to do. */
export function NextSteps({ run }: { run: any }) {
  return <section className="card"><h2>{["approved", "rejected"].includes(run.status) ? t("What happens next") : t("If the manager agrees")}</h2>
    {run.status === "rejected" ? <p>{t("Nothing more to do for this tender.")}</p> : <Lines items={run.result.next_steps} />}</section>;
}

export function Lines({ items, none }: { items: string[]; none?: string }) {
  return items.length ? <ul className="lines">{items.map((x) => <li key={x} dir="auto">{words.agentText(x)}</li>)}</ul> : <p className="quiet">{none}</p>;
}

/** The answer in ten seconds: what to do, why, and the money. */
export function Decision({ result: r, law, requirements, round }: { result: any; law: string; requirements: any[]; round: View["round"] }) {
  return <section className={`card decision ${r.decision}`}>
    <p className="over">{t("Recommendation")}</p>
    <h2>{words.decision(r.decision)}{r.partner && <>: <Own>{r.partner.name}</Own></>}</h2>
    <p className="lead">{words.meaning(r.decision)}</p>
    <h3>{t("Why")}</h3>
    <ul className="why">{reasons(r, law, requirements, round).map((x) => <li key={x.text}><StateIcon state={x.ok === null ? "attention" : x.ok ? "done" : "failed"} /><span>{x.text}</span></li>)}</ul>
    {r.finance && <MoneyLine money={r.finance} />}
  </section>;
}

/** Built from checked facts, not from the agent's text. */
function reasons(r: any, law: string, requirements: any[], { facts, steps }: View["round"]): Finding[] {
  const having = (status: string) => r.requirements.filter((a: any) => a.status === status).map((a: any) => a.id as string);
  const met = having("met"), partner = having("met_by_partner"), missing = having("not_met"), unclear = having("unclear");
  const out: Finding[] = [];
  if (!requirements.length) out.push({ ok: null, text: t("The public listing has no requirements, so nothing can be checked.") });
  if (met.length) out.push({ ok: true, text: t("Requirements we meet ourselves: {n} of {total}.", { n: met.length, total: requirements.length }) });
  for (const id of missing) out.push({ ok: false, text: t("We don't meet {id}: {text}", { id, text: requirements.find((q) => q.id === id)?.text ?? "" }) });
  if (partner.length && r.partner) {
    const limit = facts.partners.get(partner[0])?.legal_limit_pct;
    out.push({ ok: true, text: t("{name} covers {ids}.", { name: r.partner.name, ids: list(partner) }) });
    if (limit) out.push({ ok: true, text: t("The partner takes {share} of the contract. The law allows up to {limit}.", { share: pct(r.partner.share_pct), limit: pct(limit) }) });
  }
  if (steps.some((s) => s.id === "sector" && s.state === "attention")) out.push({ ok: null, text: t("The title looks like different work from ours. Check the scope before you bid.") });
  if (unclear.length) out.push({ ok: null, text: t("Not clear enough to check: {ids}.", { ids: list(unclear) }) });
  const f = r.finance as Money | null;
  if (f) out.push({ ok: f.meets_policy, text: f.meets_policy ? t("The expected margin is {margin}, above our minimum of {minimum}.", { margin: pct(f.margin_pct), minimum: pct(f.minimum_margin_pct) })
    : t("The best expected margin is {margin}, below our minimum of {minimum}.", { margin: pct(f.margin_pct), minimum: pct(f.minimum_margin_pct) }) });
  if (r.decision === "revise_price" && f?.price_for_minimum_margin) out.push({ ok: null, text: t("The lowest price that reaches our minimum is {price}.", { price: sar(f.price_for_minimum_margin) }) });
  if (!f && missing.length) out.push({ ok: null, text: t("The costs were not calculated, because we can't meet a mandatory requirement.") });
  return [...out, { ok: true, text: t("Checked under the {law}.", { law: words.law(law) }) }];
}

export function MoneyLine({ money: f }: { money: Money }) {
  return <dl className="numbers">
    <div><dt>{t("Contract value")}</dt><dd>{sar(f.contract_value)}</dd></div>
    <div><dt>{t("Total cost")}</dt><dd>{sar(f.total_cost)}</dd></div>
    <div><dt>{f.profit < 0 ? t("Loss") : t("Profit")}</dt><dd>{sar(f.profit)}</dd></div>
    <div><dt>{t("Profit margin")}</dt><dd className={f.meets_policy ? "good" : "bad"}>{pct(f.margin_pct)} <small>{t("minimum {n}", { n: pct(f.minimum_margin_pct) })}</small></dd></div>
  </dl>;
}

/** While the agent works, or when it stopped: a checklist made from its real steps. */
function Working({ run, round, app, busy, send, link }: View) {
  const stopped = run.status !== "running";
  return <div className="two">
    <section className="card"><h2>{stopped ? t("The analysis stopped") : t("Analyzing the tender")}</h2>
      {stopped ? <><Problem text={run.error || t("The server restarted during the analysis.")} /><p>{t("Nothing is lost. Everything found so far is saved, and the analysis can continue from there.")}</p>
        {app.role === "analyst" && <button className="main" disabled={busy} onClick={() => send("continue")}>{t("Continue the analysis")}</button>}</>
        : <p>{t("You can leave this page. The work continues, and the result will be in “My evaluations”.")}</p>}
      {round.question && <Note><b>{t("The manager asked")}</b>: <Own>{round.question}</Own></Note>}
      <Checklist steps={round.steps} />
      {!stopped && !round.steps.some((s) => s.state === "active") && <Loading />}
    </section>
    <aside className="card"><h2>{t("Good to know")}</h2><p>{t("Fursa decides the order of the checks itself, so steps can finish in any order.")}</p>
      <p>{run.mode === "live" ? t("This analysis uses the AI model.") : t("This analysis uses the built-in rules, without an AI model.")}</p><p><a href={link("workflow")}>{t("See every step")}</a></p></aside>
  </div>;
}

export function Checklist({ steps }: { steps: Step[] }) {
  return <ol className="checklist" aria-live="polite">{steps.filter((s) => !["tender", "manager", "report"].includes(s.id)).map((s) =>
    <li key={s.id} className={s.state}><StateIcon state={s.state} /><div><b>{s.title}</b>{s.line && <span>{s.line}</span>}</div></li>)}</ol>;
}

/** After more investigation: the question, and what is different now. */
function Updated({ rounds, events, run, link }: View) {
  const before = rounds.at(-2)!, now = rounds.at(-1)!;
  const own = splitRounds(events).at(-1)!.events.filter((e) => e.kind === "tool_call").length;
  const rows: [string, string, string][] = [
    [t("Recommendation"), words.decision(before.result.decision), words.decision(now.result.decision)],
    [t("Way to deliver"), tx(before.result.finance?.delivery_name ?? "—"), tx(now.result.finance?.delivery_name ?? "—")],
    [t("Profit margin"), before.result.finance ? pct(before.result.finance.margin_pct) : "—", now.result.finance ? pct(now.result.finance.margin_pct) : "—"],
  ];
  return <section className="card"><h2>{t("After the extra investigation")}</h2>
    <p><b>{t("The manager asked")}</b>: <Own>{now.question}</Own></p>
    <p>{t("New checks: {n}. The earlier evidence was kept.", { n: own })}</p>
    <table className="compare"><thead><tr><td /><th>{t("Before")}</th><th>{t("Now")}</th></tr></thead><tbody>{rows.map(([name, a, b]) => <tr key={name} className={a !== b ? "changed" : ""}><th scope="row">{name}</th><td>{a}</td><td>{b}</td></tr>)}</tbody></table>
    {rows.every(([, a, b]) => a === b) && <p className="quiet">{t("The recommendation did not change.")}</p>}
    {run.mode !== "live" && <Note tone="warn">{t("The built-in rules searched the law for this question and compared the ways to deliver. They cannot answer it in words.")} <a href={link("whatif")}>{t("To test other costs, people or partners, use What if.")}</a></Note>}
  </section>;
}

/** What each choice means depends on the advice: agreeing with "don't bid" must never read like a "go". */
function choicesFor(run: any): [string, string, string][] {
  const advice = run.result.decision, price = run.result.finance?.price_for_minimum_margin;
  const investigate: [string, string, string] = ["investigate", t("Request further investigation"), t("Write what you want checked. Fursa looks again and keeps the evidence it has. Then the analyst sends the result back to you.")];
  const reject: [string, string, string] = ["reject", t("Reject"), t("We don't bid. The file is closed, and your reason is saved.")];
  if (advice === "no_bid") return [["approve", t("Agree: we don't bid"), t("The file is closed. If you disagree, request further investigation and say why.")], investigate];
  if (advice === "need_info") return [["approve", t("Approve the questions"), t("The team may send the questions to the agency through Etimad. This is not an approval to bid.")], investigate, reject];
  return [["approve", t("Approve"), advice === "revise_price" && price ? t("The team may prepare the bid at {price} or more. This is an internal approval. It does not send a bid to Etimad.", { price: sar(price) })
    : t("The team may prepare the bid. This is an internal approval. It does not send a bid to Etimad.")], investigate, reject];
}

/** What the decision means for the team. */
function closing(run: any) {
  const advice = run.result.decision, price = run.result.finance?.price_for_minimum_margin;
  if (run.status === "rejected") return t("The file is closed. You can run a new analysis if something changes.");
  if (advice === "no_bid") return t("The manager agrees with the advice. We don't bid, and the file is closed.");
  if (advice === "need_info") return t("The team can send the questions to the agency through Etimad. Fursa does not send them.");
  if (advice === "revise_price" && price) return t("The team can prepare the bid at {price} or more. This is an internal approval. Nothing was sent to Etimad.", { price: sar(price) });
  return t("The team can prepare the bid. This is an internal approval. Nothing was sent to Etimad.");
}

function Decide(view: View) {
  const { run, app } = view, box = useRef<HTMLElement>(null), before = useRef(`${run.status}${app.role}`);
  useEffect(() => {  // the button that was pressed is gone, so the keyboard moves to the new heading
    const now = `${run.status}${app.role}`;
    if (now !== before.current && document.activeElement === document.body) box.current?.querySelector("h2")?.focus();
    before.current = now;
  }, [run.status, app.role]);
  return <section ref={box} className="card decide" id="decide"><DecideInside {...view} /></section>;
}

function DecideInside({ tender, run, app, busy, send }: View) {
  const [choice, setChoice] = useState("");
  const [note, setNote] = useState("");
  const { role, setRole } = app;
  const head = (text: string) => <h2 tabIndex={-1}>{text}</h2>;
  if (run.status === "draft" && run.changed) return <>{head(t("Next step"))}<p>{t("Tests are not sent to the manager. If this change is real, update the company profile and analyze again.")}</p><a className="button" href="#/company">{t("Company profile")}</a></>;
  if (run.status === "draft") return <>{head(t("Next step"))}<p>{t("Read the recommendation. If it makes sense, send it to the manager for a decision.")}</p>
    {role === "analyst" ? <button className="main" disabled={busy} onClick={() => send("submit")}>{t("Send to the manager")}</button> : <p>{t("The analyst sends it.")} <button className="link" onClick={() => setRole("analyst")}>{t("Switch to the analyst view")}</button></p>}</>;
  if (run.status !== "pending") { const last = run.decisions.at(-1); return <>
    {head(run.status === "rejected" ? t("Rejected by the manager") : run.result.decision === "no_bid" ? t("The manager agreed: we don't bid") : t("Approved by the manager"))}{last?.note && <blockquote dir="auto">{last.note}</blockquote>}
    <p>{closing(run)}</p>
    <div className="buttons"><a className="button" href={`#/reports/${run.id}`}><FileText size={16} aria-hidden /> {t("Open the report")}</a>
      {role === "analyst" && words.outcome(run) !== "approved" && <StartButton body={{ ref: tender.ref, scenario: run.scenario }} app={app} label="Analyze again" again />}</div></>; }
  if (role !== "manager") return <>{head(t("Waiting for the manager"))}<p>{t("The recommendation is with the manager. You will see the decision here.")}</p>
    <button onClick={() => setRole("manager")}>{t("Switch to the manager view")}</button></>;

  const needsNote = choice !== "approve", agreeNo = run.result.decision === "no_bid";
  return <>{head(t("Your decision"))}
    <fieldset><legend className="sr">{t("Your decision")}</legend>{choicesFor(run).map(([key, name, text]) => <label key={key} className={`choice ${choice === key ? "on" : ""}`}>
      <input type="radio" name="choice" checked={choice === key} onChange={() => setChoice(key)} /><span><b>{name}</b>{text}</span></label>)}</fieldset>
    {choice && <><label>{choice === "investigate" ? t("What should Fursa check?") : choice === "reject" ? t("Why do you reject it?") : t("Note for the team (optional)")}
      <textarea rows={3} dir="auto" value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder={choice === "investigate" ? t("For example: can we deliver this at a lower cost?") : ""} /></label>
      {needsNote && !note.trim() && <p className="quiet">{t("Please write a short note first.")}</p>}
      <button className={choice === "reject" ? "danger" : "main"} disabled={busy || (needsNote && !note.trim())} onClick={() => send("decide", { action: choice, note })}>
        {choice === "approve" ? (agreeNo ? t("Confirm: we don't bid") : t("Confirm approval")) : choice === "reject" ? t("Confirm rejection") : t("Send the request")}</button></>}
  </>;
}
