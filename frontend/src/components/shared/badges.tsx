/** Small labels for decisions, statuses and answers. Colour always comes with an icon and a word. */
import {
  Ban,
  Check,
  CircleCheck,
  CircleDashed,
  CircleHelp,
  CirclePause,
  CircleX,
  Clock,
  Handshake,
  MessageCircleQuestion,
  TrendingUp,
  X,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";
import type { Decision, RunStatus } from "@/lib/api";
import { cn } from "@/lib/utils";
import * as words from "@/lib/words";

export const DECISION_LOOKS: Record<Decision, { Icon: LucideIcon; color: string; block: string; stripe: string }> = {
  bid: { Icon: CircleCheck, color: "text-success", block: "bg-go", stripe: "text-go" },
  bid_with_partner: { Icon: Handshake, color: "text-success", block: "bg-go", stripe: "text-go" },
  raise_price: { Icon: TrendingUp, color: "text-warning", block: "bg-wait", stripe: "text-wait" },
  no_bid: { Icon: Ban, color: "text-danger", block: "bg-stop", stripe: "text-stop" },
  ask_first: { Icon: MessageCircleQuestion, color: "text-info", block: "bg-ask", stripe: "text-ask" },
};

export function DecisionLabel({ decision, className }: { decision: Decision; className?: string }) {
  const { Icon, color } = DECISION_LOOKS[decision];
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-medium", className)}>
      <Icon className={cn("size-4 shrink-0", color)} aria-hidden />
      {words.decision(decision)}
    </span>
  );
}

/** The advice on its colour, for a list that people scan. */
export function DecisionBlock({ decision, className }: { decision: Decision; className?: string }) {
  const { Icon, block } = DECISION_LOOKS[decision];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[0.8125rem] font-medium whitespace-nowrap text-ink",
        block,
        className,
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      {words.decision(decision)}
    </span>
  );
}

const STATUS_LOOKS: Record<RunStatus, { Icon: LucideIcon; color: string }> = {
  running: { Icon: CircleDashed, color: "text-brand" },
  stopped: { Icon: CirclePause, color: "text-danger" },
  waiting: { Icon: Clock, color: "text-warning" },
  approved: { Icon: Check, color: "text-success" },
  rejected: { Icon: X, color: "text-muted-foreground" },
};

export function StatusBadge({ status }: { status: RunStatus }) {
  const { Icon, color } = STATUS_LOOKS[status];
  return (
    <Badge variant="outline" className="gap-1.5 font-normal" data-status={status}>
      {status === "running" ? <Spinner className={color} /> : <Icon className={color} aria-hidden />}
      {words.status(status)}
    </Badge>
  );
}

const ANSWER_LOOKS: Record<string, { Icon: LucideIcon; color: string }> = {
  met: { Icon: CircleCheck, color: "text-success" },
  met_by_partner: { Icon: Handshake, color: "text-success" },
  not_met: { Icon: CircleX, color: "text-danger" },
  unclear: { Icon: CircleHelp, color: "text-warning" },
};

/** Do we meet one requirement? */
export function AnswerLabel({ status }: { status: string }) {
  const { Icon, color } = ANSWER_LOOKS[status] ?? ANSWER_LOOKS.unclear;
  return (
    <span className="inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap">
      <Icon className={cn("size-4 shrink-0", color)} aria-hidden />
      {words.answer(status)}
    </span>
  );
}
