/** The agent as an interactive picture: the four LangGraph steps, and the tools on the MCP server. */
import {
  Background,
  BackgroundVariant,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { Brain, ListChecks, UserCheck, Wrench, type LucideIcon } from "lucide-react";
import { useEffect, useMemo } from "react";
import { BaseNode } from "@/components/base-node";
import { Spinner } from "@/components/ui/spinner";
import type { AgentStep, Place } from "@/lib/execution";
import { getLang, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import * as words from "@/lib/words";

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

type Point = { x: number; y: number };
type Layout = {
  width: number;
  places: Record<Place, Point>;
  server: Point;
  serverSize: Size;
  toolAt: (i: number) => Point;
};
type Size = { width: number; height: number };

const PADDING = "20px";
const PLACE_SIZE = { width: 200, height: 62 };
const TOOL_SIZE = { width: 160, height: 32 };

/** Wide screens: thinking and checking in the first row, the tools in the second. */
const WIDE: Layout = {
  width: 1080,
  places: { think: { x: 0, y: 0 }, check: { x: 440, y: 0 }, you_decide: { x: 880, y: 0 }, use_tools: { x: 0, y: 140 } },
  server: { x: 232, y: 112 },
  serverSize: { width: 848, height: 118 },
  toolAt: (i) => ({ x: 14 + (i % 5) * 165, y: 34 + Math.floor(i / 5) * 40 }),
};
/** Phones: the workflow at one side, the tools at the other. */
const NARROW: Layout = {
  width: 412,
  places: { think: { x: 0, y: 0 }, use_tools: { x: 0, y: 130 }, check: { x: 0, y: 260 }, you_decide: { x: 0, y: 390 } },
  server: { x: 224, y: 0 },
  serverSize: { width: 188, height: 452 },
  toolAt: (i) => ({ x: 14, y: 38 + i * 41 }),
};

const PLACE_LOOKS: Record<Place, { Icon: LucideIcon; name: () => string; about: () => string }> = {
  think: { Icon: Brain, name: () => t("Think"), about: () => t("Pick the next step") },
  use_tools: { Icon: Wrench, name: () => t("Use tools"), about: () => t("Ask the MCP server") },
  check: { Icon: ListChecks, name: () => t("Check the answer"), about: () => t("Compare it with the facts") },
  you_decide: { Icon: UserCheck, name: () => t("You decide"), about: () => t("The agent waits for you") },
};

type PlaceData = { place: Place; visits: number; isActive: boolean; isWorking: boolean };
type ToolData = { tool: string; calls: number; isActive: boolean; isWorking: boolean };

/** Lines can start and end at every side. The dots themselves are not visible. */
const Handles = () =>
  Object.values(Position).map((side) => (
    <span key={side} className="contents">
      <Handle id={`from-${side}`} type="source" position={side} isConnectable={false} />
      <Handle id={`to-${side}`} type="target" position={side} isConnectable={false} />
    </span>
  ));

/** How many times the agent was here. Once needs no number. */
const Count = ({ n }: { n: number }) =>
  n > 1 && (
    <span className="absolute -end-1.5 -top-2 rounded-full border bg-background px-1.5 text-[0.625rem] leading-4 font-medium text-muted-foreground tabular-nums">
      ×{n}
    </span>
  );

function PlaceNode({ data }: NodeProps<Node<PlaceData>>) {
  const { Icon, name, about } = PLACE_LOOKS[data.place];
  return (
    <BaseNode
      style={PLACE_SIZE}
      tabIndex={-1}
      data-active={data.isActive}
      dir={getLang() === "ar" ? "rtl" : "ltr"}
      className={cn(
        "flex items-center gap-3 rounded-xl px-3 shadow-xs transition-[border-color,box-shadow] duration-300 hover:ring-0",
        !data.visits && "opacity-60",
        data.isActive && "border-brand opacity-100 ring-3 ring-brand/15 hover:ring-3",
      )}
    >
      <span
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground transition-colors duration-300",
          data.isActive && "bg-brand text-background",
        )}
      >
        {data.isWorking ? <Spinner /> : <Icon className="size-4" aria-hidden />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[0.8125rem] font-medium">{name()}</span>
        <span className="block truncate text-[0.6875rem] text-muted-foreground">{about()}</span>
      </span>
      <Count n={data.visits} />
      <Handles />
    </BaseNode>
  );
}

const ServerNode = ({ data }: NodeProps<Node<{ size: Size; isActive: boolean }>>) => (
  <div
    style={data.size}
    dir={getLang() === "ar" ? "rtl" : "ltr"}
    className={cn(
      "rounded-xl border border-dashed bg-muted/40 px-3.5 pt-2.5 text-[0.6875rem] text-muted-foreground transition-colors duration-300",
      data.isActive && "border-brand/60",
    )}
  >
    {t("The tools")} · {t("MCP server")}
    <Handles />
  </div>
);

const ToolNode = ({ data }: NodeProps<Node<ToolData>>) => (
  <div
    style={TOOL_SIZE}
    title={words.tool(data.tool)}
    dir={getLang() === "ar" ? "rtl" : "ltr"}
    className={cn(
      "relative flex items-center gap-1.5 rounded-lg border border-transparent px-2.5 text-[0.71875rem] text-muted-foreground/80 transition-[background-color,border-color,color] duration-300",
      data.calls > 0 && "border-border bg-card text-foreground",
      data.isActive && "border-brand bg-brand/10 font-medium text-foreground",
    )}
  >
    <span className="flex-1 truncate">{words.tool(data.tool)}</span>
    {data.isWorking && <Spinner className="size-3 text-brand" />}
    <Count n={data.calls} />
  </div>
);

const NODE_TYPES = { place: PlaceNode, server: ServerNode, tool: ToolNode };

type Props = {
  steps: AgentStep[];
  current?: AgentStep;
  isNarrow: boolean;
  openPlace: (place: Place, tool?: string) => void;
};

export function AgentGraph(props: Props) {
  return (
    <ReactFlowProvider>
      <Graph {...props} />
    </ReactFlowProvider>
  );
}

/** steps: everything that happened until now. current: the step that lights up. */
function Graph({ steps, current, isNarrow, openPlace }: Props) {
  const isArabic = getLang() === "ar";
  const layout = isNarrow ? NARROW : WIDE;
  const { fitView } = useReactFlow();
  const nodes = useMemo(() => createNodes(layout, steps, current, isArabic), [layout, steps, current, isArabic]);
  const edges = useMemo(() => createEdges(isNarrow, steps, current, isArabic), [isNarrow, steps, current, isArabic]);

  useEffect(() => {
    const onResize = () => fitView({ padding: PADDING });
    addEventListener("resize", onResize);
    return () => removeEventListener("resize", onResize);
  }, [fitView]);

  return (
    <ReactFlow
      key={`${isNarrow}`}
      nodes={nodes}
      edges={edges}
      nodeTypes={NODE_TYPES}
      onNodeClick={(_, node) =>
        node.type === "tool"
          ? openPlace("use_tools", (node.data as ToolData).tool)
          : node.type === "place" && openPlace((node.data as PlaceData).place)
      }
      fitView
      fitViewOptions={{ padding: PADDING }}
      minZoom={0.3}
      maxZoom={1.6}
      nodesDraggable={false}
      nodesConnectable={false}
      nodesFocusable={false}
      edgesFocusable={false}
      zoomOnScroll={false}
      zoomOnPinch={false}
      zoomOnDoubleClick={false}
      preventScrolling={false}
      panOnDrag={false}
      dir="ltr"
      aria-label={t("How the agent works")}
    >
      <Background variant={BackgroundVariant.Dots} gap={18} size={1} color="var(--border)" />
    </ReactFlow>
  );
}

function createNodes(layout: Layout, steps: AgentStep[], current: AgentStep | undefined, isArabic: boolean): Node[] {
  /** Arabic reads from the right, so the picture is mirrored. */
  const mirror = (point: Point, width: number, fullWidth: number): Point =>
    isArabic ? { x: fullWidth - point.x - width, y: point.y } : point;
  const common = { draggable: false, selectable: false };
  const isUsingTool = current?.place === "use_tools";

  const placeNodes: Node[] = (Object.keys(PLACE_LOOKS) as Place[]).map((place) => ({
    ...common,
    id: place,
    type: "place",
    position: mirror(layout.places[place], PLACE_SIZE.width, layout.width),
    data: {
      place,
      visits: countVisits(steps, place),
      isActive: current?.place === place,
      isWorking: current?.place === place && current.state === "working",
    } satisfies PlaceData,
  }));
  const serverNode: Node = {
    ...common,
    id: "server",
    type: "server",
    position: mirror(layout.server, layout.serverSize.width, layout.width),
    data: { size: layout.serverSize, isActive: isUsingTool },
  };
  const toolNodes: Node[] = TOOLS.map((tool, i) => ({
    ...common,
    id: tool,
    type: "tool",
    parentId: "server",
    position: mirror(layout.toolAt(i), TOOL_SIZE.width, layout.serverSize.width),
    data: {
      tool,
      calls: steps.filter((step) => step.tool === tool).length,
      isActive: current?.tool === tool,
      isWorking: current?.tool === tool && current.state === "working",
    } satisfies ToolData,
  }));
  return [...placeNodes, serverNode, ...toolNodes];
}

/** Several tool calls in a row are one visit to "use tools". */
const countVisits = (steps: AgentStep[], place: Place) =>
  steps.filter((step, i) => step.place === place && (place !== "use_tools" || steps[i - 1]?.place !== place)).length;

type Line = { from: string; to: string; leave: Position; enter: Position; label?: string; quiet?: boolean };

function createEdges(isNarrow: boolean, steps: AgentStep[], current: AgentStep | undefined, isArabic: boolean): Edge[] {
  const [start, end] = isArabic ? [Position.Left, Position.Right] : [Position.Right, Position.Left];
  const { Top, Bottom } = Position;
  const lines: Line[] = isNarrow
    ? [
        { from: "think", to: "use_tools", leave: Bottom, enter: Top },
        { from: "check", to: "you_decide", leave: Bottom, enter: Top },
        { from: "think", to: "check", leave: end, enter: end },
        { from: "use_tools", to: "server", leave: start, enter: end },
      ]
    : [
        { from: "think", to: "use_tools", leave: Bottom, enter: Top },
        { from: "think", to: "check", leave: start, enter: end, label: t("answer") },
        { from: "check", to: "you_decide", leave: start, enter: end, label: t("correct") },
        { from: "use_tools", to: "server", leave: start, enter: end },
      ];

  const previousPlace = steps.findLast((step) => step !== current && step.place !== current?.place)?.place;
  return lines.map(({ from, to, leave, enter, label }) => {
    const isToolLine = to === "server" && current?.place === "use_tools";
    const isLastMove =
      (from === previousPlace && to === current?.place) || (to === previousPlace && from === current?.place);
    const isActive = isToolLine || isLastMove;
    return {
      id: `${from}-${to}`,
      source: from,
      target: to,
      sourceHandle: `from-${leave}`,
      targetHandle: `to-${enter}`,
      type: "smoothstep",
      pathOptions: { offset: 10 },
      label,
      labelStyle: { fill: "var(--muted-foreground)", fontSize: 11 },
      animated: isActive,
      className: isActive ? "is-active" : undefined,
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 14,
        height: 14,
        color: isActive ? "var(--brand)" : "var(--muted-foreground)",
      },
      // The agent goes back from the tools to thinking, so this line has two arrows
      markerStart:
        from === "think" && to === "use_tools"
          ? {
              type: MarkerType.ArrowClosed,
              width: 14,
              height: 14,
              orient: "auto-start-reverse",
              color: isActive ? "var(--brand)" : "var(--muted-foreground)",
            }
          : undefined,
    };
  });
}
