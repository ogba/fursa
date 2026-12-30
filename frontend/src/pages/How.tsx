/** How the app works: one picture and three short cards. */
import { ArrowDown, ArrowRight, Brain, Database, Eye, Plug, User } from "lucide-react";
import { useData, type Settings } from "../lib/api";
import { t } from "../lib/i18n";
import { Problem, Title } from "../parts/ui";
import * as words from "../lib/words";

export default function How({ settings }: { settings: Settings | null }) {
  const { data: tools, error } = useData<{ name: string; description: string }[]>("/tools");
  const box = (Icon: typeof User, name: string, text: string, tag = "") => (
    <div className="box">
      <Icon size={24} aria-hidden />
      <b>{name}</b>
      {tag && <span className="tag">{tag}</span>}
      <small>{text}</small>
    </div>
  );
  return (
    <>
      <Title
        note={t("You choose a tender. The agent works step by step with tools. Code checks its answer. You decide.")}
      >
        {t("How it works")}
      </Title>
      <section className="card map">
        {box(User, t("You"), t("Choose, watch, decide"))}
        <ArrowRight className="turn arrow" aria-hidden />
        {box(Brain, t("The agent"), t("Thinks and picks the next step"), "LangGraph")}
        <ArrowRight className="turn arrow" aria-hidden />
        {box(Plug, t("The tools"), t("Read, check and calculate"), t("MCP server"))}
        <ArrowRight className="turn arrow" aria-hidden />
        {box(Database, t("The data"), t("Tenders, rules and our company"), "PostgreSQL · Qdrant")}
        <ArrowDown className="arrow record" aria-hidden />
        <div className="box eye">
          <Eye size={24} aria-hidden />
          <b>{t("The record")}</b>
          <span className="tag">Langfuse</span>
          <small>{t("Saves every step, how long it took, and your decision")}</small>
        </div>
      </section>
      <div className="three">
        <section className="card">
          <h2>LangGraph</h2>
          <p>
            {t(
              "It runs the agent as a small graph: think, use tools, check, you decide. It saves the place after every step. If the server stops, the work continues from there.",
            )}
          </p>
          <code dir="ltr">backend/app/agent/graph.py</code>
        </section>
        <section className="card">
          <h2>{t("MCP server")}</h2>
          <p>
            {t(
              "MCP is a common plug between AI agents and tools. The tools run in their own container. The agent asks which tools exist, then calls them.",
            )}
          </p>
          <code dir="ltr">backend/app/mcp/server.py</code>
        </section>
        <section className="card">
          <h2>Langfuse</h2>
          <p>
            {t(
              "It records each run, so you can see what the agent did, find slow steps and count the cost of the AI model.",
            )}
          </p>
          <code dir="ltr">backend/app/tracing/recorder.py</code>
          {settings?.langfuse ? (
            <p>
              <a href={settings.langfuse} target="_blank" rel="noreferrer">
                {t("Open Langfuse")}
              </a>
            </p>
          ) : (
            <p className="quiet">{t("It is off. Add the keys to the .env file.")}</p>
          )}
        </section>
      </div>
      <section className="card">
        <h2>{t("The tools")}</h2>
        <p className="quiet">{t("This list comes from the MCP server now. The tools only read and calculate.")}</p>
        <Problem text={error} />
        <ul className="lines">
          {tools?.map((x) => (
            <li key={x.name}>
              <div className="what">
                <b>{words.tool(x.name)}</b>
                <small dir="ltr" lang="en">
                  {x.description}
                </small>
              </div>
              <code dir="ltr">{x.name}</code>
            </li>
          ))}
        </ul>
      </section>
      <section className="card">
        <h2>{t("Why you can trust the answer")}</h2>
        <p>
          {t(
            "The AI model does not have the last word. Plain code compares its answer with what the tools found: every requirement, every number, every quoted rule. A wrong answer goes back to the agent.",
          )}
        </p>
        <code dir="ltr">backend/app/agent/guardrails.py</code>
      </section>
    </>
  );
}
