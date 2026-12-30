/** The steps of the agent, made from the saved events of an evaluation.
 *
 *  The server saves small events: "the agent thinks", "a tool was called", "the tool answered".
 *  Here we join them into steps with an input and an output. Nothing is invented: what was not saved stays empty. */
import type { Step } from "./api";
import { list, t, tx } from "./i18n";
import * as words from "./words";

/** The four places in the workflow. They have the same names in backend/app/agent/graph.py */
export type Place = "think" | "use_tools" | "check" | "you_decide";

export type AgentStep = {
  id: number;
  place: Place;
  tool?: string;
  title: string;
  requirement?: string; // the requirement that a tool checked, such as "M3"
  reason?: string; // why the agent did this, in its own words
  finding: string; // what came out, in one line
  state: "working" | "good" | "problem" | "waiting";
  input?: unknown;
  output?: unknown;
  seconds?: number;
};

export function buildAgentSteps(events: Step[], isRunning: boolean): AgentStep[] {
  const steps: AgentStep[] = [];
  events.forEach((event, index) => {
    const step = createStep(event, events, index, isRunning);
    if (step) steps.push(step);
  });
  return steps;
}

function createStep(event: Step, events: Step[], index: number, isRunning: boolean): AgentStep | null {
  if (event.kind === "node" && event.node === "think") return createThinkStep(event, events, index, isRunning);
  if (event.kind === "tool_call") return createToolStep(event, events, isRunning);
  if (event.kind === "node" && event.node === "check") return createCheckStep(event, events, index, isRunning);
  if (event.kind === "node" && event.node === "you_decide") return createWaitingStep(event, events, index);
  if (event.kind === "decision") return createDecisionStep(event);
  if (event.kind === "stopped")
    return { id: event.id, place: "think", title: t("Stopped"), finding: tx(event.message), state: "problem" };
  return null;
}

/** The agent thinks, and then it asks for tools or hands in its answer. */
function createThinkStep(event: Step, events: Step[], index: number, isRunning: boolean): AgentStep {
  const next = events[index + 1];
  const title = t("Think");
  if (!next) {
    const finding = isRunning ? t("Thinking about the next step…") : "";
    return { id: event.id, place: "think", title, finding, state: isRunning ? "working" : "good" };
  }
  const seconds = secondsBetween(event, next);
  const nextThought = events.findIndex((e, i) => i > index && e.kind === "node" && e.node === "think");
  const thisTurn = events.slice(index + 1, nextThought === -1 ? undefined : nextThought);
  const chosenTools = thisTurn.filter((e) => e.kind === "tool_call");
  const hasStopped = next.kind === "stopped";
  const handsInAnswer = next.kind === "answered" || (next.kind === "node" && next.node === "check");
  return {
    id: event.id,
    place: "think",
    title,
    seconds,
    state: hasStopped ? "problem" : "good",
    finding: hasStopped
      ? t("Stopped")
      : handsInAnswer
        ? t("Ready to answer")
        : t("Next: {tools}", { tools: list([...new Set(chosenTools.map((call) => words.tool(call.tool)))]) }),
    output: chosenTools.length
      ? chosenTools.map((call) => ({ tool: call.tool, why: call.why, args: call.args }))
      : undefined,
  };
}

function createToolStep(call: Step, events: Step[], isRunning: boolean): AgentStep | null {
  const wasTriedAgain = events.some((e) => e.kind === "tool_call" && e.call === call.call && e.id > call.id);
  if (wasTriedAgain) return null; // after a stop, the same call runs one more time
  const answer = events.find((e) => e.kind === "tool_result" && e.call === call.call);
  const found = answer && words.found(call.tool, answer.result);
  return {
    id: call.id,
    place: "use_tools",
    tool: call.tool,
    title: words.tool(call.tool),
    requirement: call.args.requirement_id,
    reason: tx(call.why),
    finding: found?.text ?? "",
    state: found ? (found.ok ? "good" : "problem") : isRunning ? "working" : "problem",
    input: call.args,
    output: answer?.result,
    seconds: answer?.seconds,
  };
}

/** Plain code compares the answer with what the tools found. */
function createCheckStep(event: Step, events: Step[], index: number, isRunning: boolean): AgentStep {
  const verdict = events[index + 1];
  const step = { id: event.id, place: "check" as const, title: t("Check the answer") };
  if (verdict?.kind === "accepted")
    return {
      ...step,
      finding: t("The answer passed all checks"),
      state: "good",
      output: { decision: verdict.decision },
      seconds: secondsBetween(event, verdict),
    };
  if (verdict?.kind === "returned")
    return {
      ...step,
      finding: t("The answer was sent back"),
      state: "problem",
      output: { problems: verdict.problems },
      seconds: secondsBetween(event, verdict),
    };
  return { ...step, finding: isRunning ? t("Checking the answer…") : "", state: isRunning ? "working" : "problem" };
}

/** The agent waits for a person. When the person has decided, the decision step takes its place. */
function createWaitingStep(event: Step, events: Step[], index: number): AgentStep | null {
  if (events[index + 1]?.kind === "decision") return null;
  return {
    id: event.id,
    place: "you_decide",
    title: t("You decide"),
    finding: t("The agent waits for you"),
    state: "waiting",
  };
}

function createDecisionStep(event: Step): AgentStep {
  const names: Record<string, string> = {
    approve: t("You agreed"),
    reject: t("You disagreed"),
    look_again: t("You asked the agent to look again"),
  };
  return {
    id: event.id,
    place: "you_decide",
    title: names[event.action],
    finding: event.note,
    state: "good",
  };
}

const secondsBetween = (from: Step, to: Step) => Math.round((Date.parse(to.at) - Date.parse(from.at)) / 100) / 10;
