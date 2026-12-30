/** The full result of one analysis. */
import type { ReactNode } from "react";
import type { Run, Step, Tender } from "../lib/api";
import Decide from "./Decide";
import { both, getLang, num, pct, sar, t, tx } from "../lib/i18n";
import { Answer, Verdict } from "./ui";
import * as words from "../lib/words";

type OpenAt = (page: number, text: string) => void;
type Props = { run: Run; tender: Tender; steps: Step[]; setRun: (run: Run) => void; openAt: OpenAt };

export default function Result({ run, tender, steps, setRun, openAt }: Props) {
  return (
    <div className="two">
      <div>
        <Advice run={run} />
        <Requirements run={run} tender={tender} steps={steps} openAt={openAt} />
        {run.result.cost && <Money result={run.result} />}
        <More result={run.result} />
      </div>
      <aside>
        <Decide run={run} setRun={setRun} />
      </aside>
    </div>
  );
}

function Advice({ run }: { run: Run }) {
  const { decision, requirements, cost, win_chance: win } = run.result;
  const unmet = requirements.filter((x: any) => x.status === "not_met").map((x: any) => x.id);
  return (
    <section className={`card answer ${decision}`}>
      <small>{t("The agent's advice")}</small>
      <h2>
        <Verdict is={decision} />
      </h2>
      <p className="lead">
        <bdi>{words.summary(run, unmet)}</bdi>
      </p>
      {(cost || win) && (
        <dl className="numbers">
          {cost && (
            <>
              <Figure name={cost.our_price ? t("Our price, estimated") : t("Contract value")}>
                {sar(cost.contract_value)}
              </Figure>
              <Figure name={t("Our total cost")}>{sar(cost.total_cost)}</Figure>
              <Figure name={t("Margin")}>
                {pct(cost.margin_pct)} <small>{t("minimum {n}", { n: pct(cost.minimum_margin_pct) })}</small>
              </Figure>
            </>
          )}
          {win && (
            <Figure name={t("Chance to win")}>
              {pct(win.win_chance_pct)} <small>{t("from {n} mock bids", { n: parseInt(win.learned_from) })}</small>
            </Figure>
          )}
        </dl>
      )}
      {run.previous?.decision && (
        <p className="quiet before">
          {t("Last time the advice was:")}{" "}
          <a href={`#/runs/${run.previous.id}/result`}>{words.decision(run.previous.decision)}</a>
        </p>
      )}
    </section>
  );
}

const Figure = ({ name, children }: { name: string; children: ReactNode }) => (
  <div>
    <dt>{name}</dt>
    <dd>{children}</dd>
  </div>
);

function Requirements({ run, tender, steps, openAt }: { run: Run; tender: Tender; steps: Step[]; openAt: OpenAt }) {
  const needs: Tender["requirements"] = run.result.needs ?? tender.requirements;

  /** What the tools found about one requirement. Each line only once, even after "look again". */
  function evidence(id: string): string[] {
    const calls = steps.filter((s) => s.kind === "tool_call" && s.args.requirement_id === id);
    const answers = calls.map((call) => steps.find((s) => s.kind === "tool_result" && s.call === call.call));
    const lines = answers.map((answer) => (answer ? words.found(answer.tool, answer.result).text : "")).filter(Boolean);
    return lines.length ? [...new Set(lines)] : [t("The sentence is too open to check.")];
  }

  return (
    <section className="card">
      <h2>{t("What the tender asks for")}</h2>
      {run.result.requirements.length === 0 && <p>{t("The agent found no clear requirements in the document.")}</p>}
      <ul className="needs">
        {run.result.requirements.map(({ id, status }: { id: string; status: string }) => {
          const need = needs.find((x) => x.id === id);
          return (
            <li key={id}>
              <div>
                <b>
                  <bdi>{id}</bdi>
                </b>{" "}
                <span dir="ltr" lang="en">
                  {need?.text}
                </span>
                {evidence(id).map((line) => (
                  <small key={line}>{line}</small>
                ))}
                {need && (
                  <button className="link" onClick={() => openAt(need.page, need.text)}>
                    {t("See it on page {n}", { n: need.page })}
                  </button>
                )}
              </div>
              <Answer is={status} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Money({ result }: { result: any }) {
  const { cost } = result;
  const costs: [string, number][] = [
    [t("Our team"), cost.team_cost],
    [t("Other costs"), cost.other_costs],
    [t("Overhead"), cost.overhead],
    [t("Money kept for surprises"), cost.reserve],
    [t("The partner's share"), cost.partner_cost],
    [t("Bank guarantee"), cost.guarantee],
  ];
  const person = (x: any) =>
    t("{people} × {role}, {months} months", { people: num(x.people), role: tx(x.role), months: num(x.months) });
  // The agent may compare the ways more than once. Show each way one time.
  const ways = [...new Map<string, any>(result.ways.map((way: any) => [way.delivery_option, way])).values()];
  return (
    <section className="card">
      <h2>{t("The money")}</h2>
      {cost.our_price && (
        <p className="quiet">
          {t("The tender gives no budget. The agent planned this team, and the price follows from it: {team}.", {
            team: cost.team.map(person).join(" · "),
          })}
        </p>
      )}
      <table className="money">
        <tbody>
          {costs
            .filter(([, amount]) => amount > 0)
            .map(([name, amount]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td>{sar(amount)}</td>
              </tr>
            ))}
          <tr className="sum">
            <th scope="row">{t("Total cost")}</th>
            <td>{sar(cost.total_cost)}</td>
          </tr>
          <tr className="sum">
            <th scope="row">{t("Profit")}</th>
            <td>{sar(cost.profit)}</td>
          </tr>
        </tbody>
      </table>
      {ways.length > 0 && (
        <>
          <h3>{t("Other ways to do the work")}</h3>
          <table className="money">
            <tbody>
              {ways.map((way) => (
                <tr key={way.cost_id}>
                  <th scope="row">{tx(way.delivery_name)}</th>
                  <td>{t("margin {n}", { n: pct(way.margin_pct) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}

function More({ result }: { result: any }) {
  return (
    <section className="card more">
      {result.partner && (
        <section>
          <h3>{t("The partner")}</h3>
          <p>
            <bdi>{result.partner.name}</bdi> ·{" "}
            {t("Wants {share} of the contract", { share: pct(result.partner.share_pct) })}
          </p>
        </section>
      )}
      <Lines title={t("Questions for the agency")} of={result.questions} />
      <Lines title={t("Risks")} of={result.risks} />
      <Lines title={t("Next steps")} of={result.next_steps} />
      {result.quotes.map((q: any) => (
        <section key={q.rule_id + q.quote}>
          <h3>{t("The rule: {title}", { title: both(q, "title") })}</h3>
          <blockquote>{getLang() === "ar" ? q.text_ar : `“${q.quote}”`}</blockquote>
        </section>
      ))}
    </section>
  );
}

function Lines({ title, of }: { title: string; of: string[] }) {
  if (of.length === 0) return null;
  return (
    <section>
      <h3>{title}</h3>
      <ul className="bullets">
        {of.map((x) => (
          <li key={x}>
            <bdi>{tx(x)}</bdi>
          </li>
        ))}
      </ul>
    </section>
  );
}
