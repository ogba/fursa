import { Arabic } from "./parts";
import { ANSWERS, DECISIONS, sar } from "./words";

const MONEY: [string, string][] = [["contract_value", "Contract value"], ["labour", "Our team"], ["partner_cost", "Partner"], ["other_costs", "Other costs"],
  ["overhead", "Overhead"], ["contingency", "Contingency"], ["guarantee_cost", "Guarantee"], ["profit", "Profit"]];

export default function Recommendation({ result, requirements, articles }: { result: any; requirements: any[]; articles: any }) {
  const text = Object.fromEntries(requirements.map((r) => [r.id, r.text]));
  const f = result.finance;
  return <div className="answer">
    <section className={`headline ${result.decision}`}>
      <span>{DECISIONS[result.decision]}</span>
      <h2>{result.headline}</h2>
      <p>{result.summary}</p>
    </section>

    {result.requirements.length > 0 && <section>
      <h3>Requirements</h3>
      <ul className="needs">{result.requirements.map((a: any) => <li key={a.id}>
        <span className={`dot ${a.status}`}>{ANSWERS[a.status]}</span>
        <div><b>{a.id}.</b> <Arabic>{text[a.id]}</Arabic><p className="quiet">{a.reason}{(result.checks[a.id] ?? []).map((c: any) => ` ${c.detail}.`).join("")}</p></div>
      </li>)}</ul>
    </section>}

    {f && <section>
      <h3>Money</h3>
      <p>Margin <b>{f.margin_pct}%</b>, our minimum is {f.minimum_margin_pct}%. {f.delivery_name}{result.partner ? `, with ${result.partner.name} doing ${result.partner.share_pct}%` : ""}.
        {!f.meets_policy && f.price_for_minimum_margin && ` The lowest price that works is ${sar(f.price_for_minimum_margin)}.`}</p>
      <table className="money"><tbody>{MONEY.filter(([key]) => f[key]).map(([key, name]) => <tr key={key} className={key}><th scope="row">{name}</th><td>{sar(f[key])}</td></tr>)}</tbody></table>
    </section>}

    <section>
      <h3>What the law says</h3>
      {result.citations.map((c: any) => { const a = articles[c.article_id]; return <figure key={c.article_id + c.quote}>
        <blockquote dir="auto">{c.quote}</blockquote>
        <figcaption>{c.why} <a href={a.url} target="_blank" rel="noreferrer">{a.name}, article {a.number}</a></figcaption>
      </figure>; })}
    </section>

    <div className="lists">
      <List title="Risks" items={result.risks} />
      <List title="Questions for the agency" items={result.questions} />
      <List title="Next steps" items={result.next_steps} />
    </div>
  </div>;
}

const List = ({ title, items }: { title: string; items: string[] }) =>
  items.length ? <section><h3>{title}</h3><ul>{items.map((i) => <li key={i}>{i}</li>)}</ul></section> : null;
