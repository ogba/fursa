/** What the tools found, as people read it: certificates, people, projects, partners.
 *  The slides, the inspector and the result all use these lists. */
import { CircleCheck, CircleX, UserRound } from "lucide-react";
import type { ReactNode } from "react";
import { day, pct, t, tx } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const Row = ({ title, hint, children }: { title: string; hint?: ReactNode; children?: ReactNode }) => (
  <li className="flex flex-wrap items-center gap-x-4 gap-y-1.5 py-3 first:pt-0 last:pb-0">
    <div className="min-w-40 flex-1">
      <p className="text-sm font-medium">{title}</p>
      {hint && <p className="text-[0.8125rem] text-muted-foreground">{hint}</p>}
    </div>
    {children}
  </li>
);

/** Good or bad, and if a partner solves it. */
function Mark({
  isGood,
  coveredByPartner,
  children,
}: {
  isGood: boolean;
  coveredByPartner?: boolean;
  children: ReactNode;
}) {
  const Icon = isGood ? CircleCheck : CircleX;
  return (
    <span className="text-end text-sm">
      <span className="inline-flex items-center gap-1.5 font-medium">
        <Icon className={cn("size-4 shrink-0", isGood ? "text-success" : "text-danger")} aria-hidden /> {children}
      </span>
      {coveredByPartner && (
        <span className="block text-[0.8125rem] text-muted-foreground">{t("A partner covers it")}</span>
      )}
    </span>
  );
}

export type Certificate = { certificate: string; valid: boolean; valid_until: string | null; covered?: boolean };

export const CertificateList = ({ certificates }: { certificates: Certificate[] }) => (
  <ul className="divide-y">
    {certificates.map((x) => (
      <Row
        key={x.certificate}
        title={tx(x.certificate)}
        hint={x.valid && x.valid_until ? t("Valid until {day}", { day: day(x.valid_until) }) : undefined}
      >
        <Mark isGood={x.valid} coveredByPartner={x.covered}>
          {x.valid ? t("We have it") : x.valid_until ? t("Not valid") : t("Missing")}
        </Mark>
      </Row>
    ))}
  </ul>
);

export type TeamRole = { role: string; free: number; needed: number; covered?: boolean };

const MOST_PEOPLE_SHOWN = 8;

/** One figure for each person we need. A dashed one is a person we don't have. */
export const TeamList = ({ roles }: { roles: TeamRole[] }) => (
  <ul className="divide-y">
    {roles.map((x) => (
      <Row key={x.role} title={tx(x.role)} hint={t("{free} free, {needed} needed", { free: x.free, needed: x.needed })}>
        <span className="flex gap-1" aria-hidden>
          {Array.from({ length: Math.min(x.needed, MOST_PEOPLE_SHOWN) }, (_, index) => (
            <span
              key={index}
              className={cn(
                "flex size-7 items-center justify-center rounded-full",
                index < x.free ? "bg-success/12 text-success" : "border border-dashed border-danger/60 text-danger/70",
              )}
            >
              <UserRound className="size-4" />
            </span>
          ))}
        </span>
        <span className="flex w-32 justify-end">
          <Mark isGood={x.free >= x.needed} coveredByPartner={x.covered && x.free < x.needed}>
            {x.free >= x.needed ? t("Enough") : t("{n} missing", { n: x.needed - x.free })}
          </Mark>
        </span>
      </Row>
    ))}
  </ul>
);

export const ProjectList = ({ projects }: { projects: { name: string; year: number }[] }) =>
  projects.length ? (
    <ul className="divide-y">
      {[...projects]
        .sort((a, b) => b.year - a.year)
        .map((project) => (
          <Row key={project.name} title={project.name}>
            <span className="text-sm text-muted-foreground tabular-nums">{project.year}</span>
          </Row>
        ))}
    </ul>
  ) : (
    <p className="text-sm text-muted-foreground">{t("No similar project")}</p>
  );

export type Partner = {
  name: string;
  share_pct: number;
  usable: boolean;
  share_allowed: boolean;
  bidder_must_hold_it?: boolean;
};

function describePartner(partner: Partner): string {
  if (partner.usable) return t("Can help");
  if (partner.bidder_must_hold_it) return t("We must hold it ourselves");
  return partner.share_allowed ? t("Not free") : t("Wants too much");
}

export const PartnerList = ({ partners }: { partners: Partner[] }) =>
  partners.length ? (
    <ul className="divide-y">
      {partners.map((partner) => (
        <Row
          key={partner.name}
          title={partner.name}
          hint={t("Wants {share} of the contract", { share: pct(partner.share_pct) })}
        >
          <Mark isGood={partner.usable}>{describePartner(partner)}</Mark>
        </Row>
      ))}
    </ul>
  ) : (
    <p className="text-sm text-muted-foreground">{t("No partner can cover it")}</p>
  );

export const RequirementTexts = ({ requirements }: { requirements: { id: string; text: string }[] }) => (
  <ol className="divide-y">
    {requirements.map((requirement) => (
      <li key={requirement.id} className="flex gap-4 py-3 text-sm first:pt-0 last:pb-0">
        <span className="w-7 shrink-0 font-mono text-[0.8125rem] leading-5 text-muted-foreground">
          {requirement.id}
        </span>
        <bdi>{requirement.text}</bdi>
      </li>
    ))}
  </ol>
);
