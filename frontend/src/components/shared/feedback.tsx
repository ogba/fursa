/** What people see while something loads, or when something goes wrong. */
import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Alert, AlertAction, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { t, tx } from "@/lib/i18n";

export function ErrorMessage({ text, action }: { text: string; action?: ReactNode }) {
  if (!text) return null;
  return (
    <Alert className="border-danger/30 bg-danger/5">
      <TriangleAlert className="text-danger" aria-hidden />
      <AlertDescription className="text-foreground">{tx(text)}</AlertDescription>
      {action && <AlertAction>{action}</AlertAction>}
    </Alert>
  );
}

/** Grey shapes in the place of the page that is coming. */
export function LoadingPage({ rows = 6 }: { rows?: number }) {
  return (
    <div role="status" aria-label={t("Loading…")} className="grid gap-8">
      <div className="grid gap-3">
        <Skeleton className="h-7 w-64" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <div className="grid gap-4">
        {Array.from({ length: rows }, (_, index) => (
          <div key={index} className="flex items-center gap-4">
            <Skeleton className="size-10 shrink-0 rounded-lg" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="hidden h-4 w-28 sm:block" />
          </div>
        ))}
      </div>
    </div>
  );
}
