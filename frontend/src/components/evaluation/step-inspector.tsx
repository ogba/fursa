/** One step of the agent, opened: why it happened, what went in and what came out. */
import { Check, Copy } from "lucide-react";
import { useState, type ReactNode } from "react";
import { MarginChart, PriceToProfitChart, uniqueWays } from "@/components/charts/money-charts";
import { CertificateList, PartnerList, ProjectList, RequirementTexts, TeamList } from "@/components/evaluation/facts";
import { DecisionLabel } from "@/components/shared/badges";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { AgentStep } from "@/lib/execution";
import { both, num, pct, t, tx } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import * as words from "@/lib/words";

type StepInspectorProps = { step: AgentStep; runId: string; isNarrow?: boolean };

/** isNarrow: inside the chat, where the title is already above it and the charts have little room. */
export function StepInspector({ step, runId, isNarrow }: StepInspectorProps) {
  const [format, setFormat] = useState("readable"); // stays the same when you open another step
  const hasData = step.input !== undefined || step.output !== undefined;
  return (
    <article data-testid="inspector" className={cn("@container grid content-start gap-4", isNarrow ? "p-3.5" : "p-5")}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className={cn("text-xl font-normal tracking-[-0.025em]", isNarrow && "sr-only")}>
            {step.title}
            {step.requirement && (
              <span className="ms-2 font-mono text-[0.8125rem] font-normal text-muted-foreground">
                <bdi>{step.requirement}</bdi>
              </span>
            )}
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
            {step.tool && (
              <span className="font-mono" dir="ltr">
                {step.tool}
              </span>
            )}
            {step.tool && !!step.seconds && " · "}
            {!!step.seconds && t("{n} seconds", { n: step.seconds })}
          </p>
        </div>
        {hasData && (
          <Tabs value={format} onValueChange={setFormat}>
            <TabsList>
              <TabsTrigger value="readable">{t("Readable")}</TabsTrigger>
              <TabsTrigger value="json">JSON</TabsTrigger>
            </TabsList>
          </Tabs>
        )}
      </header>
      {step.state === "waiting" ? (
        <div className="grid justify-items-start gap-4 border-t pt-4 text-sm">
          <p>{t("The agent only gives advice. It never sends anything.")}</p>
          <Button asChild>
            <a href={`#/runs/${runId}/result`}>{t("See the full result and decide")}</a>
          </Button>
        </div>
      ) : (
        <div
          className={cn("grid gap-5", step.input !== undefined && "@2xl:grid-cols-[15rem_minmax(0,1fr)] @2xl:gap-8")}
        >
          {step.input !== undefined && (
            <div className="grid content-start gap-5">
              {step.reason && (
                <Block title={t("Why")}>
                  <p className="text-sm">
                    <bdi>{step.reason}</bdi>
                  </p>
                </Block>
              )}
              {format === "json" ? (
                <Json title={t("Input")} value={step.input} />
              ) : (
                <ReadableInput input={step.input as object} />
              )}
            </div>
          )}
          {format === "json" && step.output !== undefined ? (
            <Json title={t("Output")} value={step.output} />
          ) : (
            <Block title={t("Output")}>
              {step.finding && step.place !== "think" && !isNarrow && (
                <p className="mb-4 text-sm">
                  <bdi>{step.finding}</bdi>
                </p>
              )}
              <ReadableOutput step={step} isNarrow={isNarrow} />
            </Block>
          )}
        </div>
      )}
    </article>
  );
}

const Block = ({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) => (
  <section className="border-t pt-4">
    <div className="mb-2 flex min-h-6 items-center justify-between">
      <h3 className="text-[0.8125rem] font-normal text-muted-foreground">{title}</h3>
      {actions}
    </div>
    {children}
  </section>
);

/** The exact data, with a button to copy it. */
function Json({ title, value }: { title: string; value: unknown }) {
  const [isCopied, setIsCopied] = useState(false);
  const text = JSON.stringify(value, null, 2);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 1500);
  };
  return (
    <Block
      title={title}
      actions={
        <Button variant="ghost" size="xs" onClick={copy}>
          {isCopied ? <Check aria-hidden /> : <Copy aria-hidden />} {isCopied ? t("Copied") : t("Copy")}
        </Button>
      }
    >
      <pre
        dir="ltr"
        tabIndex={0}
        className="max-h-96 overflow-auto rounded-lg bg-muted/60 p-3.5 font-mono text-xs leading-relaxed whitespace-pre-wrap"
      >
        {text}
      </pre>
    </Block>
  );
}

function ReadableInput({ input }: { input: object }) {
  const fields = Object.entries(input);
  return (
    <Block title={t("Input")}>
      {fields.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("This tool needs no input.")}</p>
      ) : (
        <dl className="grid gap-2.5 text-sm">
          {fields.map(([name, value]) => (
            <div key={name}>
              <dt className="text-[0.8125rem] text-muted-foreground">{words.inputName(name)}</dt>
              <dd>
                <bdi>{describeValue(value)}</bdi>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Block>
  );
}

/** Examples: 4000000 → "4,000,000". [{role: "AI Engineer", people: 2}] → "2 × AI Engineer" */
function describeValue(value: any): string {
  if (Array.isArray(value)) return value.map(describeValue).join(" · ");
  if (value?.role) return `${num(value.people)} × ${tx(value.role)}`;
  if (typeof value === "number") return num(value);
  if (typeof value === "boolean") return value ? t("Yes") : t("No");
  if (value === null || value === undefined) return "–";
  return typeof value === "object" ? JSON.stringify(value) : tx(String(value));
}

function ReadableOutput({ step, isNarrow }: { step: AgentStep; isNarrow?: boolean }) {
  const output = step.output as any;
  if (step.place === "think") return <Thought step={step} />;
  if (!output || output.error) return null;
  if (output.problems)
    return (
      <ul className="grid list-disc gap-1.5 ps-4 text-sm">
        {output.problems.map((problem: string) => (
          <li key={problem}>
            <bdi>{problem}</bdi>
          </li>
        ))}
      </ul>
    );
  if (output.decision) return <DecisionLabel decision={output.decision} />;
  switch (step.tool) {
    case "read_tender":
    case "note_requirements":
      return output.requirements ? <RequirementTexts requirements={output.requirements} /> : null;
    case "search_rules":
      return <Rules rules={output.rules} />;
    case "check_certificates":
      return <CertificateList certificates={output.certificates} />;
    case "check_team":
      return <TeamList roles={output.roles} />;
    case "check_projects":
      return <ProjectList projects={output.projects} />;
    case "find_partner":
      return (
        <PartnerList
          partners={output.partners.map((partner: any) => ({
            ...partner,
            bidder_must_hold_it: output.bidder_must_hold_it,
          }))}
        />
      );
    case "calculate_profit":
      return <PriceToProfitChart cost={output} isNarrow={isNarrow} />;
    case "compare_ways_to_deliver":
      return (
        <MarginChart ways={uniqueWays(output.ways)} minimum={output.ways[0].minimum_margin_pct} isNarrow={isNarrow} />
      );
    case "predict_win_chance":
      return (
        <div className="grid max-w-sm gap-2">
          <Progress value={output.win_chance_pct} aria-label={t("Chance to win")} />
          <p className="text-[0.8125rem] text-muted-foreground">
            {t("Estimate from {n} mock bids", { n: parseInt(output.learned_from) })} ·{" "}
            {t("Model score {n}", { n: pct(Math.round(output.score_on_unseen_bids * 100)) })}
          </p>
        </div>
      );
  }
  return null;
}

/** What the agent chose after thinking, and why. */
function Thought({ step }: { step: AgentStep }) {
  const chosenTools = step.output as { tool: string; why: string }[] | undefined;
  if (!chosenTools) return <p className="text-sm">{step.finding}</p>;
  return (
    <ol className="divide-y">
      {chosenTools.map((choice, i) => (
        <li key={i} className="py-2.5 text-sm first:pt-0 last:pb-0">
          <p className="font-medium">{words.tool(choice.tool)}</p>
          <p className="text-muted-foreground">
            <bdi>{tx(choice.why)}</bdi>
          </p>
        </li>
      ))}
    </ol>
  );
}

const Rules = ({ rules }: { rules: any[] }) => (
  <ul className="divide-y">
    {rules.map((rule) => (
      <li key={rule.rule_id} className="py-3 text-sm first:pt-0 last:pb-0">
        <p className="font-medium">{both(rule, "title")}</p>
        <p className="mt-0.5 text-muted-foreground">
          <bdi>{both(rule, "text")}</bdi>
        </p>
      </li>
    ))}
  </ul>
);
