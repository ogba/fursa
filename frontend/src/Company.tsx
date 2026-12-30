/** What the agent knows about our mock company. Switch people off to see the advice change. */
import { api, useAction, useData } from "./api";
import { day, pct, t, tx } from "./i18n";
import { Loading, Note, Problem, Title } from "./ui";

export default function Company() {
  const { data: c, error, setData } = useData("/company");
  const save = useAction();
  if (!c) return error ? <Problem text={error} /> : <Loading />;
  const Free = ({ kind, of }: { kind: string; of: any }) =>
    <button role="switch" className="switch" aria-checked={of.available} aria-label={of.name} disabled={save.busy} onClick={() => save.run(async () => setData(await api(`/company/${kind}/${of.id}`, "PUT", { available: !of.available })))}>
      <i /><span>{of.available ? t("Free") : t("Busy")}</span></button>;
  const Money = [[t("Overhead"), c.finance.overhead_pct], [t("Money kept for surprises"), c.finance.contingency_pct], [t("Bank guarantee"), c.finance.guarantee_pct], [t("Lowest margin we accept"), c.finance.min_margin_pct]];
  return <>
    <Title note={t("A made-up company. The agent compares each tender with this information.")}><bdi>{c.profile.name}</bdi></Title>
    <Note>{t("Try it: make two AI Engineers busy, then analyse “AI assistant for city services” again. The advice changes.")}</Note>
    <Problem text={save.error} />
    <div className="two">
      <section className="card"><h2>{t("Our people")}</h2><ul className="lines">{c.employees.map((e: any) => <li key={e.id}><div className="what"><b><bdi>{e.name}</bdi></b><small>{tx(e.role)}</small></div><Free kind="employees" of={e} /></li>)}</ul></section>
      <aside>
        <section className="card"><h2>{t("Partners")}</h2><ul className="lines">{c.partners.map((p: any) => <li key={p.id}><div className="what"><b><bdi>{p.name}</bdi></b><small>{t("Wants {share} of the contract", { share: pct(p.share_pct) })}</small></div><Free kind="partners" of={p} /></li>)}</ul></section>
        <section className="card"><h2>{t("Our certificates")}</h2><ul className="lines">{c.certifications.map((x: any) => <li key={x.id}><b>{tx(x.name)}</b><small>{t("until {date}", { date: day(x.valid_until) })}</small></li>)}</ul></section>
        <section className="card"><h2>{t("Finished projects")}</h2><ul className="lines">{c.projects.filter((p: any) => p.completed).map((p: any) => <li key={p.id}><bdi>{p.name}</bdi><small>{p.year}</small></li>)}</ul></section>
        <section className="card"><h2>{t("Money rules")}</h2><ul className="lines">{Money.map(([name, value]) => <li key={name}><span>{name}</span><b>{pct(value as number)}</b></li>)}</ul></section>
      </aside>
    </div>
  </>;
}
