/** The live picture: the LangGraph steps, and the tools on the MCP server. */
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Brain,
  ListChecks,
  Plug,
  UserCheck,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import type { Step } from "../lib/api";
import { t } from "../lib/i18n";
import * as words from "../lib/words";

const TOOLS = [
  "read_tender",
  "note_requirements",
  "search_rules",
  "check_certificates",
  "check_team",
  "check_projects",
  "find_partner",
  "calculate_profit",
  "compare_ways_to_deliver",
  "predict_win_chance",
];

export default function Flow({ steps, working }: { steps: Step[]; working: boolean }) {
  const nodes = steps.filter((s) => s.kind === "node");
  const now = nodes.at(-1)?.node,
    waiting = now === "you_decide" && steps.at(-1)?.kind !== "decision";
  const open = steps.findLast((s) => s.kind === "tool_call");
  const calling =
    working && now === "use_tools" && open && !steps.some((s) => s.kind === "tool_result" && s.call === open.call)
      ? open.tool
      : "";
  const node = (name: string, title: string, about: string, Icon: LucideIcon) => {
    const times = nodes.filter((s) => s.node === name).length,
      active = now === name && (working || waiting);
    return (
      <div className={`node ${name} ${active ? "now" : times ? "done" : ""}`}>
        <Icon size={22} aria-hidden />
        <b>{title}</b>
        <small>{about}</small>
        {times > 1 && <span className="times">{t("{n} times", { n: times })}</span>}
        {active && <span className="sr">{t("Now")}</span>}
      </div>
    );
  };
  return (
    <section className="card flow" aria-label={t("How the agent works")}>
      <h2>
        {t("The agent")} <span className="tag">LangGraph</span>
      </h2>
      <div className="graph">
        {node("think", t("Think"), t("Pick the next step"), Brain)}
        <ArrowRight className="turn arrow" aria-hidden />
        {node("check", t("Check the answer"), t("Compare it with the facts"), ListChecks)}
        <ArrowRight className="turn arrow" aria-hidden />
        {node("you_decide", t("You decide"), t("The agent waits for you"), UserCheck)}
        <span className="arrow down">
          <ArrowDown size={20} aria-hidden />
          <ArrowUp size={20} aria-hidden />
        </span>
        {node("use_tools", t("Use tools"), t("Ask the MCP server"), Wrench)}
        <ArrowRight className="turn arrow a3" aria-hidden />
        <div className={`server ${calling ? "now" : ""}`}>
          <b>
            <Plug size={17} aria-hidden /> {t("The tools")} <span className="tag">{t("MCP server")}</span>
          </b>
          <ul>
            {TOOLS.map((name) => {
              const times = steps.filter((s) => s.kind === "tool_result" && s.tool === name).length;
              return (
                <li key={name} className={calling === name ? "now" : times ? "done" : ""}>
                  {words.tool(name)}
                  {times > 1 && ` ×${times}`}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
