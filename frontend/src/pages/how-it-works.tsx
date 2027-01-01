/** How the app works: one picture, three short texts and the list of tools. */
import {
  Background,
  BackgroundVariant,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { Brain, Database, ExternalLink, Eye, Plug, UserRound, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { BaseNode } from "@/components/base-node";
import { ErrorMessage } from "@/components/shared/feedback";
import { PageHeader, Section } from "@/components/shared/page";
import { Skeleton } from "@/components/ui/skeleton";
import { useIsMobile } from "@/hooks/use-mobile";
import { useData, type Settings } from "@/lib/api";
import { getLang, t } from "@/lib/i18n";
import * as words from "@/lib/words";

export default function HowItWorksPage({ settings }: { settings: Settings | null }) {
  const { data: tools, error } = useData<{ name: string; description: string }[]>("/tools");
  return (
    <div className="grid gap-12">
      <PageHeader
        title={t("How it works")}
        description={t(
          "You choose a tender. The agent works step by step with tools. Code checks its answer. You decide.",
        )}
      />
      <Architecture />
      <div className="grid gap-x-10 gap-y-8 md:grid-cols-2 xl:grid-cols-4">
        <Explanation title="LangGraph" file="backend/app/agent/graph.py">
          {t(
            "It runs the agent as a small graph: think, use tools, check, you decide. It saves the place after every step. If the server stops, the work continues from there.",
          )}
        </Explanation>
        <Explanation title={t("MCP server")} file="backend/app/mcp/server.py">
          {t(
            "MCP is a common plug between AI agents and tools. The tools run in their own container. The agent asks which tools exist, then calls them.",
          )}
        </Explanation>
        <Explanation title={t("Why you can trust the answer")} file="backend/app/agent/guardrails.py">
          {t(
            "The AI model does not have the last word. Plain code compares its answer with what the tools found: every requirement, every number, every quoted rule. A wrong answer goes back to the agent.",
          )}
        </Explanation>
        <Explanation title="Langfuse" file="backend/app/tracing/recorder.py">
          {t(
            "It records each run, so you can see what the agent did, find slow steps and count the cost of the AI model.",
          )}{" "}
          {settings?.langfuse ? (
            <a
              href={settings.langfuse}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-brand underline-offset-4 hover:underline"
            >
              {t("Open Langfuse")} <ExternalLink className="size-3.5" aria-hidden />
            </a>
          ) : (
            settings && t("It is off. Add the keys to the .env file.")
          )}
        </Explanation>
      </div>
      <Section
        title={t("The tools")}
        description={t("This list comes from the MCP server now. The tools only read and calculate.")}
      >
        <ErrorMessage text={error} />
        {!tools && !error && <Skeleton className="h-80 rounded-xl" />}
        {tools && (
          <ul className="divide-y rounded-xl border bg-card">
            {tools.map((tool) => (
              <li key={tool.name} className="grid gap-x-6 gap-y-1 px-4 py-3 text-sm md:grid-cols-[15rem_1fr_auto]">
                <span className="font-medium">{words.tool(tool.name)}</span>
                <span className="text-muted-foreground" dir="ltr" lang="en">
                  {tool.description}
                </span>
                <code className="font-mono text-xs leading-5 text-muted-foreground max-md:hidden" dir="ltr">
                  {tool.name}
                </code>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

const Explanation = ({ title, file, children }: { title: string; file: string; children: ReactNode }) => (
  <section className="flex flex-col">
    <h2 className="text-xl font-normal tracking-[-0.025em]">{title}</h2>
    <p className="mt-1.5 flex-1 text-sm leading-relaxed text-pretty text-muted-foreground">{children}</p>
    <code className="mt-3 font-mono text-xs break-all text-muted-foreground" dir="ltr">
      {file}
    </code>
  </section>
);

// ---- The picture ---------------------------------------------------------------------------

type PartData = { Icon: LucideIcon; name: string; technology?: string; about: string };

const PART_SIZE = { width: 200, height: 96 };

const PartNode = ({ data: { Icon, name, technology, about } }: NodeProps<Node<PartData>>) => (
  <BaseNode
    style={PART_SIZE}
    tabIndex={-1}
    dir={getLang() === "ar" ? "rtl" : "ltr"}
    className="flex flex-col justify-center rounded-lg px-4 hover:ring-0"
  >
    <span className="flex items-center gap-2 text-[0.9375rem]">
      <Icon className="size-4 text-go" aria-hidden /> {name}
    </span>
    {technology && (
      <span className="mt-0.5 text-xs text-muted-foreground">
        <bdi>{technology}</bdi>
      </span>
    )}
    <span className="mt-1 text-xs leading-snug text-muted-foreground">{about}</span>
    {Object.values(Position).map((side) => (
      <span key={side} className="contents">
        <Handle id={`from-${side}`} type="source" position={side} isConnectable={false} />
        <Handle id={`to-${side}`} type="target" position={side} isConnectable={false} />
      </span>
    ))}
  </BaseNode>
);

const NODE_TYPES = { part: PartNode };

function Architecture() {
  const isMobile = useIsMobile();
  const isArabic = getLang() === "ar";
  const parts: ({ id: string } & PartData)[] = [
    { id: "you", Icon: UserRound, name: t("You"), about: t("Choose, watch, decide") },
    {
      id: "agent",
      Icon: Brain,
      name: t("The agent"),
      technology: "LangGraph",
      about: t("Thinks and picks the next step"),
    },
    {
      id: "tools",
      Icon: Plug,
      name: t("The tools"),
      technology: t("MCP server"),
      about: t("Read, check and calculate"),
    },
    {
      id: "data",
      Icon: Database,
      name: t("The data"),
      technology: "PostgreSQL · Qdrant",
      about: t("Tenders, rules and our company"),
    },
  ];
  const record = {
    id: "record",
    Icon: Eye,
    name: t("The record"),
    technology: "Langfuse",
    about: t("Every step, its time and your decision"),
  };
  const place = (column: number, row: number) =>
    isMobile ? { x: 0, y: column * 140 } : { x: (isArabic ? 3 - column : column) * 270, y: row * 160 };
  const nodes: Node[] = [
    ...parts.map((part, column) => ({ id: part.id, type: "part", data: part, position: place(column, 0) })),
    { id: "record", type: "part", data: record, position: isMobile ? place(4, 0) : place(1, 1) },
  ];
  const [start, end] = isMobile
    ? [Position.Bottom, Position.Top]
    : isArabic
      ? [Position.Left, Position.Right]
      : [Position.Right, Position.Left];
  const arrow = { type: MarkerType.ArrowClosed, width: 14, height: 14, color: "var(--muted-foreground)" };
  const edges: Edge[] = parts.slice(1).map((part, i) => ({
    id: part.id,
    source: parts[i].id,
    target: part.id,
    sourceHandle: `from-${start}`,
    targetHandle: `to-${end}`,
    markerEnd: arrow,
  }));
  edges.push({
    id: "record",
    source: "agent",
    target: "record",
    sourceHandle: `from-${isMobile ? Position.Right : Position.Bottom}`,
    targetHandle: `to-${isMobile ? Position.Right : Position.Top}`,
    type: "smoothstep",
    markerEnd: arrow,
    style: { strokeDasharray: "4 4" },
  });
  return (
    <div className="dark h-[40rem] overflow-hidden rounded-4xl border bg-background text-foreground md:h-[22rem]">
      <ReactFlow
        key={`${isMobile}`}
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        fitView
        fitViewOptions={{ padding: "28px", maxZoom: 1.1 }}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable={false}
        edgesFocusable={false}
        panOnDrag={false}
        zoomOnScroll={false}
        zoomOnPinch={false}
        zoomOnDoubleClick={false}
        preventScrolling={false}
        dir="ltr"
        aria-label={t("How it works")}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="var(--border)" />
      </ReactFlow>
    </div>
  );
}
