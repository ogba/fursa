import { daysUntil, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const SOON_IN_DAYS = 14;

/** How many days are left until a date. The last two weeks get a warning colour. */
export function DaysLeft({ until }: { until: string }) {
  const days = daysUntil(until);
  return (
    <span className={cn("text-xs text-muted-foreground", days <= SOON_IN_DAYS && "text-warning")}>
      {days < 0 ? t("Closed") : t("Days left: {n}", { n: days })}
    </span>
  );
}
