/** How the agent worked. While it runs, new steps appear by themselves. Later you can replay it:
 *  go step by step, or press play. The replay only reads saved steps. It never calls the AI model. */
import {
  ChevronFirst,
  ChevronLast,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Clock,
  Pause,
  Play,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { AgentGraph } from "@/components/evaluation/agent-graph";
import { StepInspector } from "@/components/evaluation/step-inspector";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Spinner } from "@/components/ui/spinner";
import { useIsMobile } from "@/hooks/use-mobile";
import type { Run, Step } from "@/lib/api";
import { buildAgentSteps, type AgentStep, type Place } from "@/lib/execution";
import { num, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const MILLISECONDS_PER_STEP = 1600;

export default function Execution({ run, events }: { run: Run; events: Step[] }) {
  const isRunning = run.status === "running";
  const steps = useMemo(() => buildAgentSteps(events, isRunning), [events, isRunning]);
  const [chosenIndex, setChosenIndex] = useState<number | null>(null); // null: follow the newest step
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState("1");
  const isNarrow = useIsMobile(1024);

  const lastIndex = steps.length - 1;
  const index = Math.min(chosenIndex ?? lastIndex, lastIndex);
  const current: AgentStep | undefined = steps[index];
  const stepsUntilNow = useMemo(() => steps.slice(0, index + 1), [steps, index]);

  function goTo(next: number) {
    setIsPlaying(false);
    setChosenIndex(isRunning && next >= lastIndex ? null : Math.max(0, Math.min(next, lastIndex)));
  }
  function play() {
    if (index >= lastIndex) setChosenIndex(0); // at the end, play starts again
    setIsPlaying(!isPlaying);
  }
  useEffect(() => {
    if (!isPlaying) return;
    if (index >= lastIndex) return setIsPlaying(false);
    const timer = setTimeout(() => setChosenIndex(index + 1), MILLISECONDS_PER_STEP / Number(speed));
    return () => clearTimeout(timer);
  }, [isPlaying, index, lastIndex, speed]);

  /** A click in the picture opens the last step at that place. */
  function openPlace(place: Place, tool?: string) {
    const found = steps.findLastIndex((step) => step.place === place && (!tool || step.tool === tool));
    if (found >= 0) goTo(found);
  }

  if (!current)
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
        <Spinner /> {t("The agent is starting…")}
      </p>
    );
  return (
    <div
      data-testid="execution"
      className="@container flex flex-col overflow-hidden rounded-2xl border bg-card lg:h-[calc(100svh-15rem)] lg:min-h-[42rem]"
    >
      <div className="dark h-[29rem] shrink-0 bg-background text-foreground lg:h-[clamp(16.5rem,27cqw,21rem)]">
        <AgentGraph steps={stepsUntilNow} current={current} isNarrow={isNarrow} openPlace={openPlace} />
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-y px-3 py-2">
        <div className="flex items-center gap-0.5">
          <ReplayButton name={t("First step")} Icon={ChevronFirst} onClick={() => goTo(0)} disabled={index === 0} />
          <ReplayButton
            name={t("Step back")}
            Icon={ChevronLeft}
            onClick={() => goTo(index - 1)}
            disabled={index === 0}
          />
          <Button
            variant="outline"
            size="icon"
            onClick={play}
            disabled={isRunning}
            aria-label={isPlaying ? t("Pause") : t("Play")}
          >
            {isPlaying ? <Pause aria-hidden /> : <Play className="rtl:rotate-180" aria-hidden />}
          </Button>
          <ReplayButton
            name={t("Step forward")}
            Icon={ChevronRight}
            onClick={() => goTo(index + 1)}
            disabled={index === lastIndex}
          />
          <ReplayButton
            name={t("Last step")}
            Icon={ChevronLast}
            onClick={() => goTo(lastIndex)}
            disabled={index === lastIndex}
          />
        </div>
        <Slider
          className="min-w-24 flex-1"
          value={[index]}
          max={Math.max(lastIndex, 1)}
          onValueChange={([next]) => goTo(next)}
          aria-label={t("Step")}
        />
        <span data-testid="step-count" className="text-[0.8125rem] text-muted-foreground tabular-nums" dir="ltr">
          {index + 1} / {steps.length}
        </span>
        <Select value={speed} onValueChange={setSpeed}>
          <SelectTrigger size="sm" aria-label={t("Speed")} className="max-sm:hidden">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {["0.5", "1", "2", "4"].map((value) => (
              <SelectItem key={value} value={value}>
                {value}×
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <div className="flex min-h-0 flex-col max-lg:max-h-80 max-lg:border-b lg:border-e">
          <StepList steps={steps} index={index} isReplaying={isPlaying} open={goTo} />
          <RunFacts run={run} />
        </div>
        <ScrollArea className="min-h-0" type="auto">
          <StepInspector step={current} runId={run.id} />
        </ScrollArea>
      </div>
    </div>
  );
}

type ReplayButtonProps = { name: string; Icon: typeof Play; onClick: () => void; disabled: boolean };

const ReplayButton = ({ name, Icon, onClick, disabled }: ReplayButtonProps) => (
  <Button variant="ghost" size="icon" aria-label={name} title={name} onClick={onClick} disabled={disabled}>
    <Icon className="rtl:rotate-180" aria-hidden />
  </Button>
);

type StepListProps = { steps: AgentStep[]; index: number; isReplaying: boolean; open: (index: number) => void };

function StepList({ steps, index, isReplaying, open }: StepListProps) {
  const box = useRef<HTMLOListElement>(null);
  useEffect(() => {
    // Keep the current step in sight. We only move this list, never the page.
    const list = box.current!;
    const row = list.children[index] as HTMLElement | undefined;
    if (!row) return;
    const isAbove = row.offsetTop < list.scrollTop;
    const isBelow = row.offsetTop + row.offsetHeight > list.scrollTop + list.clientHeight;
    if (isAbove || isBelow) list.scrollTo({ top: row.offsetTop - list.clientHeight / 2, behavior: "smooth" });
  }, [index, steps.length]);
  return (
    <ol ref={box} data-testid="steps" className="relative min-h-0 flex-1 overflow-y-auto p-2">
      {steps.map((step, i) => (
        <li key={step.id}>
          <button
            onClick={() => open(i)}
            aria-current={i === index ? "step" : undefined}
            className={cn(
              "flex w-full items-start gap-2.5 rounded-sm px-2.5 py-1.5 text-start transition-[background-color,opacity] outline-none hover:bg-muted/70 focus-visible:ring-2 focus-visible:ring-ring",
              step.tool && "ps-8",
              i === index &&
                "bg-accent shadow-[inset_2px_0_0_var(--brand)] hover:bg-accent rtl:shadow-[inset_-2px_0_0_var(--brand)]",
              isReplaying && i > index && "opacity-40",
            )}
          >
            <StepIcon state={step.state} />
            <span className="min-w-0 flex-1">
              <span className="flex items-baseline gap-2">
                <span className="truncate text-[0.8125rem] leading-5 font-medium">{step.title}</span>
                {step.requirement && (
                  <bdi className="truncate font-mono text-[0.6875rem] text-muted-foreground">{step.requirement}</bdi>
                )}
                {!!step.seconds && (
                  <span className="ms-auto shrink-0 text-[0.6875rem] text-muted-foreground tabular-nums">
                    {t("{n} s", { n: step.seconds })}
                  </span>
                )}
              </span>
              {step.finding && (
                <span
                  dir="auto"
                  className="block truncate text-xs leading-[1.125rem] text-muted-foreground rtl:text-right"
                >
                  {step.finding}
                </span>
              )}
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function StepIcon({ state }: { state: AgentStep["state"] }) {
  const className = "mt-[3px] size-3.5 shrink-0";
  if (state === "working") return <Spinner className={cn(className, "text-brand")} />;
  if (state === "waiting") return <Clock className={cn(className, "text-warning")} aria-hidden />;
  if (state === "problem") return <CircleAlert className={cn(className, "text-warning")} aria-hidden />;
  return <CircleCheck className={cn(className, "text-success")} aria-hidden />;
}

/** Who did the thinking, how long it took and how many tokens it used. */
function RunFacts({ run }: { run: Run }) {
  const facts = [run.mode === "live" ? t("AI model") : t("Built-in rules")];
  if (run.status !== "running") facts.push(t("{n} seconds", { n: run.seconds }));
  if (run.usage.input) facts.push(t("{n} tokens", { n: num(run.usage.input + run.usage.output) }));
  return <p className="border-t px-4 py-2.5 text-xs text-muted-foreground tabular-nums">{facts.join(" · ")}</p>;
}
