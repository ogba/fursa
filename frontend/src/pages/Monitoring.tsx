import { useData } from "../api";
import { num, pct, t, tx } from "../i18n";
import type { App } from "../main";
import { toolName } from "../tender/History";
import { Badge, Loading, Problem, Status, TenderName, Title } from "../ui";

const percent = (n: number) => pct(Math.round(n * 100));

/** For the technical team. A business user never needs this page. */
export default function Monitoring(_: { app: App }) {
  const { data: d, error } = useData("/monitoring");
  const { data: health } = useData("/health?ask_openai=true");
  if (!d) return error ? <Problem text={error} /> : <Loading />;
  const m = d.model, r = d.runs;
  return <>
    <Title crumbs={[[t("Settings"), "#/settings"]]} note={t("For the technical team: is the app healthy, is the sector model still accurate, and what does it cost?")}>{t("System monitoring")}</Title>
    <section className="card"><h2>{t("Services")}</h2><ul className="services">{health && Object.entries<string>(health).map(([name, value]) => <li key={name}><b>{tx(name)}</b> <Badge state={value === "ok" ? "done" : "attention"}>{tx(value)}</Badge></li>)}</ul></section>
    <section className="card"><h2>{t("Sector model on new tenders")}</h2>
      <p>{t("It learned from {n} older tenders. Each row is a later group it had never seen. The simple guess always picks the most common sector.", { n: num(m.trained_on) })}</p>
      <table className="rows"><thead><tr><th>{t("File published")}</th><th>{t("Tenders")}</th><th>{t("Right")}</th><th>{t("Simple guess")}</th><th>{t("Fair score (F1)")}</th></tr></thead>
        <tbody>{[m.held_out, ...m.weekly].map((w: any) => <tr key={w.period}><td data-label={t("File published")}>{w.period}</td><td data-label={t("Tenders")}>{num(w.rows)}</td><td data-label={t("Right")}>{percent(w.accuracy)}</td><td data-label={t("Simple guess")}>{percent(w.baseline)}</td><td data-label={t("Fair score (F1)")}>{w.macro_f1.toFixed(2)}</td></tr>)}</tbody></table>
      <p>{t("For IT tenders: {a} of its IT picks were right, and it found {b} of them all. Train it again if a week drops well below the first row.", { a: percent(m.it_precision), b: percent(m.it_recall) })}</p></section>
    <div className="pair">
      <section className="card"><h2>{t("Analyses")}</h2><table className="money"><tbody>
        {([[t("Total"), r.total], [t("With the AI model"), r.live], [t("Stopped with an error"), r.failed], [t("Recommendations sent back for correction"), r.returned],
          [t("Average time with the AI model"), r.average_seconds ? `${r.average_seconds} s` : t("None yet")], [t("Tokens"), num(r.tokens)], [t("Estimated cost"), `$${r.cost.toFixed(2)}`]] as [string, any][]).map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody></table></section>
      <section className="card"><h2>{t("Checks")}</h2><table className="rows"><thead><tr><th>{t("Check")}</th><th>{t("Used")}</th><th>{t("Errors")}</th><th>{t("Average time")}</th></tr></thead>
        <tbody>{d.tools.map((x: any) => <tr key={x.tool}><td data-label={t("Check")}>{toolName(x.tool)}</td><td data-label={t("Used")}>{x.calls}</td><td data-label={t("Errors")}>{x.errors}</td><td data-label={t("Average time")}>{x.seconds} s</td></tr>)}</tbody></table></section>
    </div>
    <section className="card"><h2>{t("Last analyses")}</h2><table className="rows"><thead><tr><th>{t("Tender")}</th><th>{t("Status")}</th><th>{t("Seconds")}</th><th>{t("Tokens")}</th><th>{t("Cost")}</th></tr></thead>
      <tbody>{d.recent.map((x: any) => <tr key={x.id}><td data-label={t("Tender")}><a href={`#/assessments/${x.id}`}><TenderName of={x} /></a><small>{x.mode === "live" ? t("AI model") : t("Built-in rules")}</small></td>
        <td data-label={t("Status")}><Status is={x.status} /></td><td data-label={t("Seconds")}>{x.seconds}</td><td data-label={t("Tokens")}>{num(x.tokens)}</td><td data-label={t("Cost")}>${x.cost.toFixed(3)}</td></tr>)}</tbody></table></section>
  </>;
}
