/** What the agent knows about our mock company. Switch people off to see the advice change. */
import { useState, type FormEvent } from "react";
import { api, useAction, useData } from "../lib/api";
import { day, pct, t, tx } from "../lib/i18n";
import { Loading, Note, Problem, Title } from "../parts/ui";

export default function Company() {
  const { data: c, error, setData } = useData("/company");
  const save = useAction();
  if (!c) return error ? <Problem text={error} /> : <Loading />;
  const Free = ({ kind, of }: { kind: string; of: any }) => (
    <button
      role="switch"
      className="switch"
      aria-checked={of.available}
      aria-label={of.name}
      disabled={save.busy}
      onClick={() =>
        save.run(async () => setData(await api(`/company/${kind}/${of.id}`, "PUT", { available: !of.available })))
      }
    >
      <i />
      <span>{of.available ? t("Free") : t("Busy")}</span>
    </button>
  );
  return (
    <>
      <Title note={t("A made-up company. The agent compares each tender with this information.")}>
        <bdi>{c.profile.name}</bdi>
      </Title>
      <Note>
        {t(
          "Try it: make two AI Engineers busy, then analyse “AI assistant for city services” again. The advice changes.",
        )}
      </Note>
      <Problem text={save.error} />
      <div className="two">
        <section className="card">
          <h2>{t("Our people")}</h2>
          <ul className="lines">
            {c.employees.map((e: any) => (
              <li key={e.id}>
                <div className="what">
                  <b>
                    <bdi>{e.name}</bdi>
                  </b>
                  <small>{tx(e.role)}</small>
                </div>
                <Free kind="employees" of={e} />
              </li>
            ))}
          </ul>
        </section>
        <aside>
          <MoneyRules of={c.finance} saved={setData} />
          <section className="card">
            <h2>{t("Partners")}</h2>
            <ul className="lines">
              {c.partners.map((p: any) => (
                <li key={p.id}>
                  <div className="what">
                    <b>
                      <bdi>{p.name}</bdi>
                    </b>
                    <small>{t("Wants {share} of the contract", { share: pct(p.share_pct) })}</small>
                  </div>
                  <Free kind="partners" of={p} />
                </li>
              ))}
            </ul>
          </section>
          <section className="card">
            <h2>{t("Our certificates")}</h2>
            <ul className="lines">
              {c.certifications.map((x: any) => (
                <li key={x.id}>
                  <b>{tx(x.name)}</b>
                  <small>{t("until {date}", { date: day(x.valid_until) })}</small>
                </li>
              ))}
            </ul>
          </section>
          <section className="card">
            <h2>{t("Finished projects")}</h2>
            <ul className="lines">
              {c.projects
                .filter((p: any) => p.completed)
                .map((p: any) => (
                  <li key={p.id}>
                    <bdi>{p.name}</bdi>
                    <small>{p.year}</small>
                  </li>
                ))}
            </ul>
          </section>
        </aside>
      </div>
    </>
  );
}

/** The percentages behind every price. */
function MoneyRules({ of, saved }: { of: Record<string, number>; saved: (company: any) => void }) {
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  const rules: [string, string, string, number][] = [
    ["overhead_pct", t("Overhead"), t("added to the cost of the team"), 100],
    ["contingency_pct", t("Money kept for surprises"), t("added to the team and other costs"), 50],
    ["guarantee_pct", t("Bank guarantee"), t("of the price"), 10],
    ["min_margin_pct", t("Lowest margin we accept"), t("below this, the agent can't say bid"), 45],
    ["target_margin_pct", t("Margin we aim for"), t("sets our price when a tender gives no budget"), 45],
  ];
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setDone(false);
    run(async () => {
      saved(
        await api("/company/finance", "PUT", Object.fromEntries(rules.map(([key]) => [key, Number(form.get(key))]))),
      );
      setDone(true);
    });
  };
  return (
    <section className="card">
      <h2>{t("Money rules")}</h2>
      <form className="money-rules" onSubmit={send} onChange={() => setDone(false)}>
        <ul className="lines">
          {rules.map(([key, name, hint, max]) => (
            <li key={key}>
              <label className="what" htmlFor={key}>
                <b>{name}</b>
                <small>{hint}</small>
              </label>
              <span className="percent" dir="ltr">
                <input
                  id={key}
                  name={key}
                  type="number"
                  inputMode="decimal"
                  min={0}
                  max={max}
                  step="any"
                  required
                  defaultValue={of[key]}
                />
                %
              </span>
            </li>
          ))}
        </ul>
        <div className="save">
          <button className="main" disabled={busy}>
            {t("Save")}
          </button>
          <span role="status" className="quiet">
            {done && t("Saved. The next analysis uses these numbers.")}
          </span>
        </div>
        <Problem text={error} />
      </form>
    </section>
  );
}
