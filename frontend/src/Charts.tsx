/** Two simple charts. Every number is also written next to its bar, and in the cost table. */
import { pct, sar, t, tx } from "./i18n";
import type { Money } from "./lib/facts";

export function costLines(m: Money): [string, number][] {
  const lines: [string, number][] = [
    [t("Our team"), m.labour], [t("Partner"), m.partner_cost], [t("Other project costs"), m.other_costs], [t("Overhead"), m.overhead],
    [t("Reserve for surprises"), m.contingency], [t("Bank guarantee"), m.guarantee_cost],
  ];
  return lines.filter(([, value]) => value > 0);
}

/** Where the contract value goes. One scale for all bars, so they can be compared. */
export function CostChart({ money }: { money: Money }) {
  const top = Math.max(money.contract_value, money.total_cost);
  const bar = (name: string, value: number, kind = "") => <div key={name} className={`barrow ${kind}`} title={`${name}: ${sar(value)}`}>
    <span>{name}</span><i><em style={{ inlineSize: `${Math.max(0.5, (Math.abs(value) / top) * 100)}%` }} /></i><b>{sar(value)}</b></div>;
  return <figure className="chart"><figcaption>{t("Where the contract value goes")}</figcaption>
    {bar(t("Contract value"), money.contract_value, "whole")}
    {costLines(money).sort((a, b) => b[1] - a[1]).map(([name, value]) => bar(name, value))}
    {bar(money.profit < 0 ? t("Loss") : t("Profit"), money.profit, money.meets_policy ? "gain" : "below")}
  </figure>;
}

/** The margin of each way to deliver, against the lowest margin our policy accepts. */
export function MarginChart({ options, chosen }: { options: Money[]; chosen?: string }) {
  const floor = options[0].minimum_margin_pct;
  const values = options.map((o) => o.margin_pct);
  const low = Math.min(0, ...values), high = Math.max(floor, ...values) * 1.15, at = (v: number) => ((v - low) / (high - low)) * 100;
  return <figure className="chart margin"><figcaption>{options.length > 1 ? t("Profit margin for each way to deliver") : t("Profit margin against our policy")}</figcaption>
    {options.map((o) => <div key={o.finance_id} className={`barrow ${o.meets_policy ? "gain" : "below"}`} title={`${tx(o.delivery_name)}: ${pct(o.margin_pct)}`}>
      <span>{tx(o.delivery_name)}{options.length > 1 && o.finance_id === chosen && <small>{t("Used in the recommendation")}</small>}</span>
      <i><em style={{ insetInlineStart: `${at(Math.min(0, o.margin_pct))}%`, inlineSize: `${Math.max(0.5, at(Math.max(0, o.margin_pct)) - at(Math.min(0, o.margin_pct)))}%` }} /><s style={{ insetInlineStart: `${at(floor)}%` }} /></i>
      <b>{pct(o.margin_pct)}</b></div>)}
    <p className="key"><s /> {t("Our lowest acceptable margin: {n}", { n: pct(floor) })}</p>
  </figure>;
}
