import { CostChart, costLines, MarginChart } from "../Charts";
import { list, pct, sar, t, tx } from "../i18n";
import type { Money } from "../lib/facts";
import { Empty, StateIcon } from "../ui";
import { MoneyLine } from "./Summary";
import type { View } from "./Workspace";

export default function Finances({ run, round }: View) {
  const { facts, result } = round;
  const money: Money | undefined = result ? result.finance : facts.options[0];
  if (!money) return <Empty title={t("There is no calculation")}><p>{!run ? t("Analyze the tender to see the costs and the profit.") : run.status === "running" ? t("The numbers appear here when the costs are ready.")
    : result?.requirements.some((a: any) => a.status === "not_met") ? t("The costs were not calculated, because we can't meet a mandatory requirement.") : t("The tender doesn't give enough information to calculate the costs.")}</p></Empty>;
  const best = [...facts.options].sort((a, b) => b.margin_pct - a.margin_pct)[0], p = run.policy;
  const answers = [
    { ok: money.profit > 0, text: money.profit > 0 ? t("Yes, it makes a profit of {profit}.", { profit: sar(money.profit) }) : t("No, it would lose {loss}.", { loss: sar(-money.profit) }), ask: t("Does it make money?") },
    { ok: money.meets_policy, text: money.meets_policy ? t("Yes, {margin} is above our minimum of {minimum}.", { margin: pct(money.margin_pct), minimum: pct(money.minimum_margin_pct) }) : t("No, {margin} is below our minimum of {minimum}.", { margin: pct(money.margin_pct), minimum: pct(money.minimum_margin_pct) }), ask: t("Is the margin good enough?") },
    ...(facts.options.length > 1 ? [{ ok: best.delivery_option !== money.delivery_option ? null : best.meets_policy, text: best.delivery_option === money.delivery_option ? `${tx(best.delivery_name)} (${pct(best.margin_pct)})`
      : t("{best} would give {a}. The recommendation uses {used} with {b}. Compare them before you price the bid.", { best: tx(best.delivery_name), a: pct(best.margin_pct), used: tx(money.delivery_name), b: pct(money.margin_pct) }), ask: t("Which way of delivering is best?") }] : []),
    ...(!money.meets_policy && money.price_for_minimum_margin ? [{ ok: null, text: sar(money.price_for_minimum_margin), ask: t("What is the lowest price that works?") }] : []),
  ];
  return <>
    <section className="card"><h2>{t("Is this contract worth it?")}</h2>
      <dl className="answers">{answers.map((a) => <div key={a.ask}><dt>{a.ask}</dt><dd><StateIcon state={a.ok === null ? "attention" : a.ok ? "done" : "failed"} /> {a.text}</dd></div>)}</dl>
      <MoneyLine money={money} /></section>
    <div className="pair"><div className="card"><CostChart money={money} /></div><div className="card"><MarginChart options={facts.options.length ? facts.options : [money]} chosen={money.finance_id} /></div></div>
    <div className="pair">
      <section className="card"><h2>{t("The calculation")}</h2><CostTable money={money} /></section>
      <section className="card"><h2>{t("What we assumed")}</h2><ul className="lines">
        <li>{t("The contract value and the team size come from the tender document.")}</li>
        <li>{t("Way to deliver: {name}.", { name: tx(money.delivery_name) })}</li>
        <li>{t("Salaries are the monthly costs in the company profile.")}</li>
        <li>{t("Overhead: {a} of the team cost. Reserve for surprises: {b} of the team and other project costs. Bank guarantee: {c} of the contract.", { a: pct(p.overhead_pct), b: pct(p.contingency_pct), c: pct(p.guarantee_pct) })}</li>
        {p.cost_increase_pct !== 0 && <li>{t("Costs changed by {n}.", { n: pct(p.cost_increase_pct) })}</li>}
        {result?.partner && <li>{t("{name} is paid {share} of the contract.", { name: result.partner.name, share: pct(result.partner.share_pct) })}</li>}
        <li>{t("Ways to deliver in our policy: {names}.", { names: list(p.delivery_options.map((o: any) => tx(o.name))) })}</li></ul></section>
    </div>
  </>;
}

export function CostTable({ money }: { money: Money }) {
  return <table className="money"><tbody>
    <tr><th scope="row">{t("Contract value")}</th><td>{sar(money.contract_value)}</td></tr>
    {costLines(money).map(([name, value]) => <tr key={name}><th scope="row">{name}</th><td>{sar(-value)}</td></tr>)}
    <tr className="sum"><th scope="row">{t("Total cost")}</th><td>{sar(money.total_cost)}</td></tr>
    <tr className="sum"><th scope="row">{money.profit < 0 ? t("Loss") : t("Profit")}</th><td>{sar(money.profit)} ({pct(money.margin_pct)})</td></tr>
  </tbody></table>;
}
