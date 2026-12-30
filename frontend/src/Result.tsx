/** The full result, and your decision. */
import { useState } from "react";
import { api, useAction, type Run, type Step, type Tender } from "./api";
import { both, getLang, num, own, pct, sar, t, time, tx } from "./i18n";
import { Answer, Note, Problem, Verdict } from "./ui";
import * as words from "./words";

export default function Result({ run, tender, steps, setRun, openAt }: { openAt: (page: number, mark: string) => void; run: Run; tender: Tender; steps: Step[]; setRun: (r: Run) => void }) {
  const r = run.result, c = r.cost, win = r.win_chance;
  const needs: Tender["requirements"] = r.needs ?? tender.requirements;
  const at = (id: string) => needs.find((q) => q.id === id);
  const unmet = r.requirements.filter((x: any) => x.status === "not_met").map((x: any) => x.id);
  /** What the tools found about one requirement. Without a repeat, even after "look again". */
  const evidence = (id: string) => [...new Set(steps.filter((s) => s.kind === "tool_call" && s.args.requirement_id === id).map((s) => {
    const done = steps.find((x) => x.kind === "tool_result" && x.call === s.call); return done ? words.found(s.tool, done.result).text : ""; }))].filter(Boolean);
  const Lines = ({ title, of }: { title: string; of: string[] }) => of.length ? <section><h3>{title}</h3><ul className="bullets">{of.map((x) => <li key={x}><bdi>{tx(x)}</bdi></li>)}</ul></section> : null;
  const costs: [string, number][] = c ? [[t("Our team"), c.team_cost], [t("Other costs"), c.other_costs], [t("Overhead"), c.overhead], [t("Money kept for surprises"), c.reserve], [t("The partner's share"), c.partner_cost], [t("Bank guarantee"), c.guarantee]] : [];

  return <div className="two">
    <div>
      <section className={`card answer ${r.decision}`}>
        <small>{t("The agent's advice")}</small>
        <h2><Verdict is={r.decision} /></h2>
        <p className="lead"><bdi>{words.summary(run, unmet)}</bdi></p>
        {(c || win) && <dl className="numbers">
          {c && <><div><dt>{c.our_price ? t("Our price, estimated") : t("Contract value")}</dt><dd>{sar(c.contract_value)}</dd></div><div><dt>{t("Our total cost")}</dt><dd>{sar(c.total_cost)}</dd></div>
            <div><dt>{t("Margin")}</dt><dd>{pct(c.margin_pct)} <small>{t("minimum {n}", { n: pct(c.minimum_margin_pct) })}</small></dd></div></>}
          {win && <div><dt>{t("Chance to win")}</dt><dd>{pct(win.win_chance_pct)} <small>{t("from {n} mock bids", { n: parseInt(win.learned_from) })}</small></dd></div>}
        </dl>}
        {run.previous?.decision && <p className="quiet before">{t("Last time the advice was:")} <a href={`#/runs/${run.previous.id}/result`}>{words.decision(run.previous.decision)}</a></p>}
      </section>

      <section className="card"><h2>{t("What the tender asks for")}</h2>
        {r.requirements.length ? <ul className="needs">{r.requirements.map((x: any) => <li key={x.id}>
          <div><b><bdi>{x.id}</bdi></b> <span dir="ltr" lang="en">{at(x.id)?.text}</span>
            {(evidence(x.id).length ? evidence(x.id) : [t("The sentence is too open to check.")]).map((line) => <small key={line}>{line}</small>)}
            {at(x.id) && <button className="link" onClick={() => openAt(at(x.id)!.page, at(x.id)!.text)}>{t("See it on page {n}", { n: at(x.id)!.page })}</button>}</div><Answer is={x.status} /></li>)}</ul>
          : <p>{t("The agent found no clear requirements in the document.")}</p>}
      </section>

      {c && <section className="card"><h2>{t("The money")}</h2>
        {c.our_price && <p className="quiet">{t("The tender gives no budget. The agent planned this team, and the price follows from it: {team}.", { team: c.team.map((m: any) => t("{people} × {role}, {months} months", { people: num(m.people), role: tx(m.role), months: num(m.months) })).join(" · ") })}</p>}
        <table className="money"><tbody>
          {costs.filter(([, n]) => n > 0).map(([name, n]) => <tr key={name}><th scope="row">{name}</th><td>{sar(n)}</td></tr>)}
          <tr className="sum"><th scope="row">{t("Total cost")}</th><td>{sar(c.total_cost)}</td></tr>
          <tr className="sum"><th scope="row">{t("Profit")}</th><td>{sar(c.profit)}</td></tr></tbody></table>
        {r.ways.length > 0 && <><h3>{t("Other ways to do the work")}</h3><table className="money"><tbody>{r.ways.filter((w: any, i: number, all: any[]) => all.findIndex((o) => o.delivery_option === w.delivery_option) === i).map((w: any) =>
          <tr key={w.cost_id}><th scope="row">{tx(w.delivery_name)}</th><td>{t("margin {n}", { n: pct(w.margin_pct) })}</td></tr>)}</tbody></table></>}
      </section>}

      <section className="card more">
        {r.partner && <section><h3>{t("The partner")}</h3><p><bdi>{r.partner.name}</bdi> · {t("Wants {share} of the contract", { share: pct(r.partner.share_pct) })}</p></section>}
        <Lines title={t("Questions for the agency")} of={r.questions} /><Lines title={t("Risks")} of={r.risks} /><Lines title={t("Next steps")} of={r.next_steps} />
        {r.quotes.map((q: any) => <section key={q.rule_id + q.quote}><h3>{t("The rule: {title}", { title: both(q, "title") })}</h3><blockquote>{getLang() === "ar" ? q.text_ar : `“${q.quote}”`}</blockquote></section>)}
      </section>
    </div>
    <aside><Decide run={run} setRun={setRun} /></aside>
  </div>;
}

function Decide({ run, setRun }: { run: Run; setRun: (r: Run) => void }) {
  const [asking, setAsking] = useState<"" | "reject" | "look_again">("");
  const [note, setNote] = useState("");
  const { busy, error, run: act } = useAction();
  const send = (action: string) => act(async () => {
    const next = await api<Run>(`/runs/${run.id}/decide`, "POST", { action, note });
    setAsking(""); setNote(""); setRun(next);
    if (action === "look_again") location.hash = `#/runs/${run.id}/steps`;
  });
  const last = run.decisions.at(-1);
  if (run.status !== "waiting") return last && last.action !== "look_again" ? <section className="card" role="status"><h2>{last.action === "approve" ? words.agree(run.result.decision, run.result.cost?.lowest_good_price) : t("You disagreed")}</h2>
    {last.note && <p><bdi>{last.note}</bdi></p>}<p className="quiet">{time(last.at)}</p></section> : null;
  return <section className="card decide"><h2>{t("You decide")}</h2>
    <p>{t("The agent only gives advice. It never sends anything.")}</p>
    <button className="main" disabled={busy} onClick={() => send("approve")}>{words.agree(run.result.decision, run.result.cost?.lowest_good_price)}</button>
    <button aria-expanded={asking === "reject"} onClick={() => setAsking(asking === "reject" ? "" : "reject")}>{t("Disagree")}</button>
    <button aria-expanded={asking === "look_again"} onClick={() => setAsking(asking === "look_again" ? "" : "look_again")}>{t("Ask the agent to look again")}</button>
    {asking && <form onSubmit={(e) => { e.preventDefault(); send(asking); }}>
      <label>{asking === "reject" ? t("Why do you disagree?") : t("What should it look at?")}<textarea rows={3} maxLength={1000} required autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder={asking === "look_again" ? t("For example: how can a bidder use a partner?") : ""} /></label>
      {asking === "look_again" && run.mode === "offline" && <Note>{t("The built-in rules can't answer in words. They search the rulebook with your question and compare the costs again.")}</Note>}
      <button className="main" disabled={busy || !note.trim()}>{own(t("Send"))}</button></form>}
    <Problem text={error} />
  </section>;
}
