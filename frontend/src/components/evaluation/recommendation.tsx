/** The recommendation, from the most important fact to the details. Your decision stays beside it.
 *  The columns follow the room on the page, because the chat can take some of it. */
import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import { MarginChart, PriceToProfitChart, uniqueWays } from "@/components/charts/money-charts";
import type { DocumentPlace } from "@/components/document/document-sheet";
import { DecisionPanel } from "@/components/evaluation/decision-panel";
import { AnswerLabel, DECISION_LOOKS } from "@/components/shared/badges";
import { Section } from "@/components/shared/page";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { Decision, Run, Step, Tender } from "@/lib/api";
import { both, getLang, list, num, pct, sar, t, tx } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import * as words from "@/lib/words";

type Props = {
  run: Run;
  tender: Tender;
  steps: Step[];
  setRun: (run: Run) => void;
  openDocument: (place: DocumentPlace) => void;
};

export function Recommendation({ run, tender, steps, setRun, openDocument }: Props) {
  const { result } = run;
  return (
    <div className="@container">
      <div className="grid grid-cols-1 gap-8 @2xl:grid-cols-[minmax(0,1fr)_16rem] @5xl:grid-cols-[minmax(0,1fr)_20rem] @5xl:gap-10">
        <div className="@container grid min-w-0 content-start gap-10">
          <Advice run={run} />
          <Requirements run={run} tender={tender} steps={steps} openDocument={openDocument} />
          {result.cost && <Money result={result} />}
          <MoreDetails result={result} />
        </div>
        <aside>
          <DecisionPanel run={run} setRun={setRun} />
        </aside>
      </div>
    </div>
  );
}

function Advice({ run }: { run: Run }) {
  const { result } = run;
  const { Icon, color } = DECISION_LOOKS[result.decision as Decision];
  return (
    <section aria-label={t("The agent's advice")}>
      <p className="text-sm text-muted-foreground">{t("The agent's advice")}</p>
      <h2
        data-testid="advice"
        className="mt-1.5 flex items-center gap-3 text-[2rem] leading-tight font-semibold tracking-[-0.03em]"
      >
        <Icon className={cn("size-8 shrink-0", color)} strokeWidth={1.75} aria-hidden />
        {words.decision(result.decision)}
      </h2>
      <p className="mt-2 max-w-prose text-[1.0625rem] leading-relaxed text-pretty">{words.reason(result)}</p>
      <KeyNumbers result={result} />
      {run.mode === "live" && (
        <div className="mt-6 max-w-prose">
          <h3 className="mb-2 text-sm font-medium">{t("In the agent's words")}</h3>
          <div className="grid gap-1.5 text-sm leading-relaxed text-muted-foreground">
            {words.sentences(result.summary).map((sentence) => (
              <p key={sentence}>
                <bdi>{sentence}</bdi>
              </p>
            ))}
          </div>
        </div>
      )}
      {run.previous?.decision && (
        <p data-testid="previous-advice" className="mt-4 text-sm text-muted-foreground">
          {t("Last time the advice was:")}{" "}
          <a
            href={`#/runs/${run.previous.id}/result`}
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            {words.decision(run.previous.decision)}
          </a>
        </p>
      )}
    </section>
  );
}

/** What the advice rests on: the requirements, the margin, the profit and the chance to win. */
function KeyNumbers({ result }: { result: any }) {
  const { requirements, cost, win_chance: winChance } = result;
  const idsWith = (status: string) => requirements.filter((x: any) => x.status === status).map((x: any) => x.id);
  const missing = idsWith("not_met");
  const unclear = idsWith("unclear");
  const byPartner = idsWith("met_by_partner");
  const metCount = requirements.length - missing.length - unclear.length;

  function describeRequirements(): string {
    if (!requirements.length) return t("None found in the document");
    if (missing.length) return t("We don't meet {ids}", { ids: list(missing) });
    if (unclear.length) return t("Not clear: {ids}", { ids: list(unclear) });
    if (byPartner.length) return t("With a partner for {ids}", { ids: list(byPartner) });
    return t("We meet all of them");
  }

  return (
    <dl className="mt-7 grid grid-cols-2 gap-x-8 gap-y-6 border-y py-5 @2xl:auto-cols-fr @2xl:grid-flow-col @2xl:grid-cols-none">
      <KeyNumber
        name={t("Requirements")}
        value={requirements.length ? t("{n} of {all}", { n: metCount, all: requirements.length }) : "0"}
        tone={missing.length ? "bad" : metCount && metCount === requirements.length ? "good" : undefined}
        meaning={describeRequirements()}
      />
      {cost && (
        <KeyNumber
          name={t("Margin")}
          value={pct(cost.margin_pct)}
          tone={cost.good_enough ? "good" : "bad"}
          meaning={
            cost.good_enough
              ? t("Above our minimum of {n}", { n: pct(cost.minimum_margin_pct) })
              : t("Below our minimum of {n}", { n: pct(cost.minimum_margin_pct) })
          }
        />
      )}
      {cost && (
        <KeyNumber
          name={cost.profit < 0 ? t("Loss") : t("Profit")}
          value={sar(Math.abs(cost.profit))}
          meaning={t("Price {price}", { price: sar(cost.contract_value) })}
        />
      )}
      {winChance && (
        <KeyNumber
          name={t("Chance to win")}
          value={pct(winChance.win_chance_pct)}
          meaning={t("Estimate from {n} mock bids", { n: parseInt(winChance.learned_from) })}
        />
      )}
    </dl>
  );
}

type KeyNumberProps = { name: string; value: string; meaning: string; tone?: "good" | "bad" };

const KeyNumber = ({ name, value, meaning, tone }: KeyNumberProps) => (
  <div>
    <dt className="text-[0.8125rem] text-muted-foreground">{name}</dt>
    <dd className="mt-1 text-xl font-semibold tracking-[-0.02em] whitespace-nowrap tabular-nums">{value}</dd>
    <dd
      className={cn(
        "mt-0.5 text-[0.8125rem] text-muted-foreground",
        tone === "good" && "text-success",
        tone === "bad" && "text-danger",
      )}
    >
      {meaning}
    </dd>
  </div>
);

type RequirementsProps = Pick<Props, "run" | "tender" | "steps" | "openDocument">;

function Requirements({ run, tender, steps, openDocument }: RequirementsProps) {
  const texts: Tender["requirements"] = run.result.needs ?? tender.requirements;

  /** What the tools found about one requirement. Each line only once, even after "look again". */
  function findEvidence(requirementId: string): string[] {
    const calls = steps.filter((s) => s.kind === "tool_call" && s.args.requirement_id === requirementId);
    const answers = calls.map((call) => steps.find((s) => s.kind === "tool_result" && s.call === call.call));
    const lines = answers.map((answer) => (answer ? words.found(answer.tool, answer.result).text : "")).filter(Boolean);
    return lines.length ? [...new Set(lines)] : [t("The sentence is too open to check.")];
  }

  return (
    <Section title={t("What the tender asks for")}>
      {run.result.requirements.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("The agent found no clear requirements in the document.")}</p>
      )}
      <ul className="divide-y rounded-xl border" data-testid="requirements">
        {run.result.requirements.map(({ id, status }: { id: string; status: string }) => {
          const requirement = texts.find((x) => x.id === id);
          return (
            <li key={id}>
              <Collapsible defaultOpen={status === "not_met" || status === "unclear"}>
                <CollapsibleTrigger className="group flex w-full items-start gap-4 px-4 py-3 text-start text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset max-sm:flex-wrap">
                  <span className="w-7 shrink-0 font-mono text-[0.8125rem] leading-5 text-muted-foreground">{id}</span>
                  <span className="min-w-0 flex-1 leading-5" lang="en">
                    <bdi>{requirement?.text}</bdi>
                  </span>
                  <span className="flex items-center gap-2 max-sm:w-full max-sm:ps-11">
                    <AnswerLabel status={status} />
                    <ChevronDown
                      className="size-4 text-muted-foreground transition-transform group-data-[state=open]:rotate-180"
                      aria-hidden
                    />
                  </span>
                </CollapsibleTrigger>
                <CollapsibleContent className="px-4 pb-3.5 text-sm sm:ps-15">
                  {findEvidence(id).map((line) => (
                    <p key={line} className="text-muted-foreground">
                      {line}
                    </p>
                  ))}
                  {requirement && (
                    <Button
                      variant="link"
                      className="no-print mt-1 h-auto p-0"
                      onClick={() => openDocument({ page: requirement.page, mark: requirement.text })}
                    >
                      {t("See it on page {n}", { n: requirement.page })}
                    </Button>
                  )}
                </CollapsibleContent>
              </Collapsible>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

function Money({ result }: { result: any }) {
  const { cost } = result;
  const ways = uniqueWays(result.ways);
  const describePeople = (x: any) =>
    t("{people} × {role}, {months} months", { people: num(x.people), role: tx(x.role), months: num(x.months) });
  const priceRise = Math.round((cost.lowest_good_price / cost.contract_value - 1) * 1000) / 10;
  return (
    <>
      <Section
        title={t("From the price to the profit")}
        description={
          cost.our_price
            ? t("The tender gives no budget. The agent planned this team, and the price follows from it: {team}.", {
                team: cost.team.map(describePeople).join(" · "),
              })
            : t("All amounts are in Saudi riyal.")
        }
      >
        <PriceToProfitChart cost={cost} />
        {!cost.good_enough && cost.lowest_good_price > 0 && (
          <p className="mt-4 rounded-lg bg-muted px-4 py-3 text-sm">
            {t("For a margin of {n}, the price must be", { n: pct(cost.minimum_margin_pct) })}{" "}
            <b className="font-semibold tabular-nums">{sar(cost.lowest_good_price)}</b>{" "}
            <span className="text-muted-foreground">({t("{n} higher", { n: pct(priceRise) })})</span>
          </p>
        )}
      </Section>
      {ways.length > 0 && (
        <Section
          title={t("Other ways to do the work")}
          description={t("The margin of each way. The line is the lowest margin we accept.")}
        >
          <MarginChart ways={ways} minimum={cost.minimum_margin_pct} />
        </Section>
      )}
    </>
  );
}

function MoreDetails({ result }: { result: any }) {
  return (
    <div className="grid gap-x-10 gap-y-8 border-t pt-8 sm:grid-cols-2">
      {result.partner && (
        <Detail title={t("The partner")}>
          <p>
            <bdi className="font-medium text-foreground">{result.partner.name}</bdi>
            <br />
            {t("Wants {share} of the contract", { share: pct(result.partner.share_pct) })}
          </p>
        </Detail>
      )}
      <DetailList title={t("Questions for the agency")} lines={result.questions} />
      <DetailList title={t("Risks")} lines={result.risks} />
      <DetailList title={t("Next steps")} lines={result.next_steps} />
      {result.quotes.map((quote: any) => (
        <Detail key={quote.rule_id + quote.quote} title={t("The rule: {title}", { title: both(quote, "title") })}>
          <blockquote className="border-s-2 ps-3">{getLang() === "ar" ? quote.text_ar : `“${quote.quote}”`}</blockquote>
        </Detail>
      ))}
    </div>
  );
}

const Detail = ({ title, children }: { title: string; children: ReactNode }) => (
  <section>
    <h3 className="mb-2 text-sm font-semibold">{title}</h3>
    <div className="text-sm leading-relaxed text-pretty text-muted-foreground">{children}</div>
  </section>
);

function DetailList({ title, lines }: { title: string; lines: string[] }) {
  if (lines.length === 0) return null;
  return (
    <Detail title={title}>
      <ul className="grid list-disc gap-1.5 ps-4 marker:text-muted-foreground/50">
        {lines.map((line) => (
          <li key={line}>
            <bdi>{tx(line)}</bdi>
          </li>
        ))}
      </ul>
    </Detail>
  );
}
