/** The full result of one analysis. */
import { CircleCheck, CircleHelp, CircleX } from "lucide-react";
import type { ReactNode } from "react";
import type { Run, Step, Tender } from "../lib/api";
import Decide from "./Decide";
import { both, getLang, list, num, pct, sar, t, tx } from "../lib/i18n";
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

/** The advice, from the most important fact to the details: the decision, what it rests on, the money, the words. */
function Advice({ run }: { run: Run }) {
  const { decision, cost, summary } = run.result;
  return (
    <section className={`answer ${decision}`}>
      <header>
        <p>{t("The agent's advice")}</p>
        <h2>
          <Verdict is={decision} />
        </h2>
        <p className="reason">{words.reason(run.result)}</p>
      </header>
      <Checks result={run.result} />
      {cost && <Sum cost={cost} />}
      {run.mode === "live" && (
        <div className="explain">
          <h3>{t("In the agent's words")}</h3>
          <ul className="bullets">
            {words.sentences(summary).map((sentence) => (
              <li key={sentence}>
                <bdi>{sentence}</bdi>
              </li>
            ))}
          </ul>
        </div>
      )}
      {run.previous?.decision && (
        <p className="before">
          {t("Last time the advice was:")}{" "}
          <a href={`#/runs/${run.previous.id}/result`}>{words.decision(run.previous.decision)}</a>
        </p>
      )}
    </section>
  );
}

/** What the advice rests on: the requirements, the margin and the chance to win. */
function Checks({ result }: { result: any }) {
  const { requirements, cost, win_chance: win } = result;
  const ids = (status: string) => requirements.filter((x: any) => x.status === status).map((x: any) => x.id);
  const missing = ids("not_met"),
    unclear = ids("unclear"),
    byPartner = ids("met_by_partner");
  const covered = requirements.length - missing.length - unclear.length;
  return (
    <dl className="checks">
      <Check
        name={t("Requirements")}
        value={requirements.length ? t("{n} of {all}", { n: covered, all: requirements.length }) : "0"}
        tone={missing.length ? "bad" : unclear.length || !requirements.length ? "warn" : "good"}
      >
        {!requirements.length && t("None found in the document")}
        {missing.length > 0 && t("We don't meet {ids}", { ids: list(missing) })}
        {!missing.length && unclear.length > 0 && t("Not clear: {ids}", { ids: list(unclear) })}
        {!missing.length &&
          !unclear.length &&
          byPartner.length > 0 &&
          t("With a partner for {ids}", { ids: list(byPartner) })}
        {covered > 0 && covered === requirements.length && !byPartner.length && t("We meet all of them")}
      </Check>
      {cost && (
        <Check
          name={t("Margin")}
          value={pct(cost.margin_pct)}
          tone={cost.good_enough ? "good" : "bad"}
          meter={{ value: cost.margin_pct, of: 50, line: cost.minimum_margin_pct }}
        >
          {cost.good_enough
            ? t("Above our minimum of {n}", { n: pct(cost.minimum_margin_pct) })
            : t("Below our minimum of {n}", { n: pct(cost.minimum_margin_pct) })}
        </Check>
      )}
      {win && (
        <Check name={t("Chance to win")} value={pct(win.win_chance_pct)} meter={{ value: win.win_chance_pct, of: 100 }}>
          {t("Estimate from {n} mock bids", { n: parseInt(win.learned_from) })}
        </Check>
      )}
    </dl>
  );
}

const MARKS = { good: CircleCheck, bad: CircleX, warn: CircleHelp };

/** One fact: its name, a big value, a small bar with the minimum on it, and what it means. */
function Check(props: {
  name: string;
  value: string;
  tone?: keyof typeof MARKS;
  meter?: { value: number; of: number; line?: number };
  children: ReactNode;
}) {
  const { name, value, tone, meter, children } = props;
  const Mark = tone && MARKS[tone];
  const share = (n: number) => `${Math.max(0, Math.min(100, (n / (meter?.of ?? 100)) * 100))}%`;
  return (
    <div className={tone && `is-${tone}`}>
      <dt>{name}</dt>
      <dd>
        <span className="value">
          {value} {Mark && <Mark size={22} aria-hidden />}
        </span>
        {meter && (
          <span className="meter" aria-hidden>
            <span style={{ inlineSize: share(meter.value) }} />
            {meter.line !== undefined && <i style={{ insetInlineStart: share(meter.line) }} />}
          </span>
        )}
        <small>{children}</small>
      </dd>
    </div>
  );
}

/** The price, less our cost, is the profit. If that is too little: the price we would need. */
function Sum({ cost }: { cost: any }) {
  const rise = Math.round((cost.lowest_good_price / cost.contract_value - 1) * 1000) / 10;
  return (
    <div className="sum-up">
      <dl>
        <div>
          <dt>{cost.our_price ? t("Our price, estimated") : t("Contract value")}</dt>
          <dd>{sar(cost.contract_value)}</dd>
        </div>
        <span aria-hidden>−</span>
        <div>
          <dt>{t("Our total cost")}</dt>
          <dd>{sar(cost.total_cost)}</dd>
        </div>
        <span aria-hidden>=</span>
        <div className={cost.good_enough ? "is-good" : "is-bad"}>
          <dt>{cost.profit < 0 ? t("Loss") : t("Profit")}</dt>
          <dd>{sar(Math.abs(cost.profit))}</dd>
        </div>
      </dl>
      {!cost.good_enough && cost.lowest_good_price > 0 && (
        <p>
          {t("For a margin of {n}, the price must be", { n: pct(cost.minimum_margin_pct) })}{" "}
          <b>{sar(cost.lowest_good_price)}</b> <span>({t("{n} higher", { n: pct(rise) })})</span>
        </p>
      )}
    </div>
  );
}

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
