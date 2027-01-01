/** The frame of a page: its title, its sections and the facts in a row. */
import type { ReactNode } from "react";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { usePageTitle } from "@/components/shell/page-title";
import { cn } from "@/lib/utils";

type PageHeaderProps = {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  logoOf?: { logo?: string; agency: string };
};

export function PageHeader({ title, description, actions, logoOf }: PageHeaderProps) {
  usePageTitle(title);
  return (
    <header className="flex flex-col gap-4 lg:flex-row lg:items-center">
      <div className="flex min-w-0 flex-1 items-start gap-4">
        {logoOf && <OrganizationLogo of={logoOf} className="size-14 rounded-xl" />}
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-[1.15] font-normal tracking-[-0.03em] md:text-[1.875rem] text-pretty">
            {title}
          </h1>
          {description && <div className="mt-2 text-[0.9375rem] text-pretty text-muted-foreground">{description}</div>}
        </div>
      </div>
      {actions && <div className="no-print flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

type SectionProps = {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
};

export function Section({ title, description, actions, className, children }: SectionProps) {
  return (
    <section className={className}>
      <div className="mb-4 flex items-end gap-4">
        <div className="flex-1">
          <h2 className="text-xl leading-snug font-normal tracking-[-0.025em]">{title}</h2>
          {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}

/** Facts in one row, with thin lines between them. */
export const FactRow = ({ children, className }: { children: ReactNode; className?: string }) => (
  <dl
    className={cn(
      "grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border sm:auto-cols-fr sm:grid-flow-col sm:grid-cols-none",
      className,
    )}
  >
    {children}
  </dl>
);

export const Fact = ({ name, children, hint }: { name: string; children: ReactNode; hint?: ReactNode }) => (
  <div className="flex flex-col gap-1 bg-card px-4 py-4 md:px-5 max-sm:last:odd:col-span-2">
    <dt className="text-[0.8125rem] text-muted-foreground">{name}</dt>
    <dd className="text-lg leading-snug font-normal tracking-[-0.02em] tabular-nums">{children}</dd>
    {hint && <dd className="text-xs text-muted-foreground">{hint}</dd>}
  </div>
);
