/** The evaluations of one tender, the newest first. */
import { DecisionLabel, StatusBadge } from "@/components/shared/badges";
import type { ShortRun } from "@/lib/api";
import { t, time } from "@/lib/i18n";

export const EvaluationList = ({ evaluations }: { evaluations: ShortRun[] }) => (
  <ul className="divide-y">
    {evaluations.map((evaluation) => (
      <li key={evaluation.id} className="relative flex items-center gap-3 py-3 first:pt-0 last:pb-0">
        <div className="min-w-0 flex-1 text-sm">
          <a
            href={`#/runs/${evaluation.id}/${evaluation.decision ? "result" : "steps"}`}
            className="outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring"
          >
            {evaluation.decision ? (
              <DecisionLabel decision={evaluation.decision} />
            ) : (
              <span className="text-muted-foreground">{t("No result")}</span>
            )}
          </a>
          <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
            {t("Analysis {n}", { n: evaluation.number })} · {time(evaluation.created_at)}
          </p>
        </div>
        <StatusBadge status={evaluation.status} />
      </li>
    ))}
  </ul>
);
