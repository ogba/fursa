/** The logo of the organisation. Without one, we show the first letters of its name. */
import { cn } from "@/lib/utils";

export function OrganizationLogo({ of, className }: { of: { logo?: string; agency: string }; className?: string }) {
  const initials = of.agency
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border",
        of.logo ? "bg-white p-1 dark:border-white/20" : "bg-muted text-xs font-semibold text-muted-foreground",
        className,
      )}
    >
      {of.logo ? <img src={of.logo} alt="" className="size-full object-contain" /> : initials || "?"}
    </span>
  );
}
