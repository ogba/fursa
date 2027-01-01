/** The advice of the agent as one block of colour. The result and the last slide both start with it. */
import type { ReactNode } from "react";
import { DECISION_LOOKS } from "@/components/shared/badges";
import type { Decision } from "@/lib/api";
import { cn } from "@/lib/utils";
import * as words from "@/lib/words";

type Props = { label: string; result: any; isSmall?: boolean; className?: string; children?: ReactNode };

export function AdviceBlock({ label, result, isSmall, className, children }: Props) {
  const { Icon, block } = DECISION_LOOKS[result.decision as Decision];
  return (
    <div className={cn("@container flex flex-col rounded-2xl p-6 text-ink @2xl:p-8", block, className)}>
      <div className="flex items-start justify-between gap-4">
        <p className="text-[0.9375rem]">{label}</p>
        <Icon className="size-7 shrink-0" strokeWidth={1.5} aria-hidden />
      </div>
      <div className="mt-auto pt-10">
        <h2
          data-testid="advice"
          className={cn(
            "leading-[1.02] font-light tracking-[-0.01em] text-balance",
            isSmall ? "text-[clamp(2.25rem,13cqi,3.5rem)]" : "text-[clamp(2.75rem,19cqi,5rem)]",
          )}
        >
          {words.decision(result.decision)}
        </h2>
        <p className="mt-3 max-w-[36rem] text-lg leading-snug text-pretty">{words.reason(result)}</p>
        {children}
      </div>
    </div>
  );
}
