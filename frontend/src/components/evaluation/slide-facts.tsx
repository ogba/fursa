/** What a slide shows beside its answer. Each question has its own picture, made from what the tools found. */
import { Check, UserRound, X } from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import { MarginChart, PriceToProfitChart } from "@/components/charts/money-charts";
import { describePartner, type Certificate, type Partner, type TeamRole } from "@/components/evaluation/facts";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import type { Tender } from "@/lib/api";
import { both, day, pct, sar, t, tx } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { Slide } from "@/lib/walkthrough";

export function SlideFacts({ slide }: { slide: Slide }) {
  const { facts } = slide;
  switch (slide.topic) {
    case "tender":
      return <TenderPaper tender={facts.tender} needs={facts.needs} />;
    case "certificates":
      return <CertificateCards certificates={facts} />;
    case "people":
      return <TeamSeats roles={facts} />;
    case "projects":
      return <ProjectYears projects={facts} />;
    case "partner":
      return <PartnerShares partners={facts} />;
    case "profit":
      return (
        <div className="grid gap-7">
          <PriceToProfitChart cost={facts.cost} size="compact" />
          {facts.ways.length > 0 && (
            <div className="border-t pt-4">
              <MarginChart ways={facts.ways} minimum={facts.cost.minimum_margin_pct} size="compact" />
            </div>
          )}
        </div>
      );
    case "chance":
      return <HundredBids chance={facts} />;
    default:
      return null;
  }
}

/** Parts that appear one after the other. */
const Appear = ({ order, className, children }: { order: number; className?: string; children: ReactNode }) => (
  <motion.li
    initial={{ opacity: 0, y: 10 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ delay: 0.08 + Math.min(order, 8) * 0.05, duration: 0.3, ease: "easeOut" }}
    className={className}
  >
    {children}
  </motion.li>
);

/** The tender as a sheet of paper, with the lines that we must meet. */
function TenderPaper({ tender, needs }: { tender: Tender; needs: Tender["requirements"] }) {
  const about = [
    tender.value && sar(tender.value),
    tender.months && t("{n} months", { n: tender.months }),
    tender.closing && `${t("Closes")} ${day(tender.closing)}`,
  ].filter(Boolean);
  return (
    <div className="light rounded-lg bg-card p-5 text-foreground @xl:p-7">
      <div className="flex items-center gap-3.5 border-b pb-4">
        <OrganizationLogo of={tender} className="size-10" />
        <div className="min-w-0">
          <p className="leading-snug font-medium text-balance">{both(tender, "title")}</p>
          <p className="text-[0.8125rem] text-muted-foreground">{both(tender, "agency")}</p>
        </div>
      </div>
      {about.length > 0 && (
        <p className="border-b py-3 text-[0.8125rem] text-muted-foreground tabular-nums">{about.join(" · ")}</p>
      )}
      <ol className="grid gap-3.5 pt-4">
        {needs.map((need, i) => (
          <Appear key={need.id} order={i} className="flex items-start gap-3.5 text-sm leading-snug">
            <span className="w-9 shrink-0 rounded-sm bg-go py-0.5 text-center font-mono text-xs">{need.id}</span>
            <span lang="en">
              <bdi>{need.text}</bdi>
            </span>
          </Appear>
        ))}
      </ol>
    </div>
  );
}

const Covered = () => <span className="text-[0.8125rem] text-warning">{t("A partner covers it")}</span>;

/** One card for each certificate. A dashed card is one that we don't have. */
const CertificateCards = ({ certificates }: { certificates: Certificate[] }) => (
  <ul className={cn("grid gap-3", certificates.length > 1 && "@xs:grid-cols-2")}>
    {certificates.map((x, i) => {
      const Icon = x.valid ? Check : X;
      return (
        <Appear
          key={x.certificate}
          order={i}
          className={cn(
            "flex min-h-36 flex-col rounded-lg p-4",
            x.valid ? "bg-accent" : "border border-dashed border-danger/70",
          )}
        >
          <Icon className={cn("size-5", x.valid ? "text-success" : "text-danger")} aria-hidden />
          <span className="mt-auto pt-5 text-[1.0625rem] leading-snug text-balance">{tx(x.certificate)}</span>
          <span className={cn("mt-1 text-[0.8125rem]", x.valid ? "text-muted-foreground" : "text-danger")}>
            {!x.valid
              ? x.valid_until
                ? t("Not valid")
                : t("Missing")
              : x.valid_until
                ? t("Valid until {day}", { day: day(x.valid_until) })
                : t("We have it")}
          </span>
          {!x.valid && x.covered && <Covered />}
        </Appear>
      );
    })}
  </ul>
);

const MOST_SEATS = 10;

/** One seat for each person we need. An empty seat is a person we don't have. */
const TeamSeats = ({ roles }: { roles: TeamRole[] }) => (
  <ul className="divide-y">
    {roles.map((x, i) => {
      const missing = Math.max(0, x.needed - x.free);
      return (
        <Appear
          key={x.role}
          order={i}
          className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-4 first:pt-0 last:pb-0"
        >
          <span className="grid">
            <span className="text-[1.0625rem]">{tx(x.role)}</span>
            <span className="text-[0.8125rem] text-muted-foreground tabular-nums">
              {t("{free} free, {needed} needed", { free: x.free, needed: x.needed })}
            </span>
            {missing > 0 && x.covered && <Covered />}
          </span>
          <span className="flex flex-wrap gap-1.5" aria-hidden>
            {Array.from({ length: Math.min(x.needed, MOST_SEATS) }, (_, seat) => (
              <span
                key={seat}
                className={cn(
                  "grid h-14 w-11 place-items-center rounded-md",
                  seat < x.free ? "bg-go text-ink" : "border border-dashed border-danger/70 text-danger",
                )}
              >
                <UserRound className="size-5" strokeWidth={1.5} />
              </span>
            ))}
          </span>
        </Appear>
      );
    })}
  </ul>
);

/** Finished projects under their year, the newest first. */
function ProjectYears({ projects }: { projects: { name: string; year: number }[] }) {
  if (!projects.length) return <p className="text-muted-foreground">{t("No similar project")}</p>;
  const years = [...new Set(projects.map((project) => project.year))].sort((a, b) => b - a);
  return (
    <ol className="divide-y">
      {years.map((year, i) => (
        <Appear key={year} order={i} className="flex items-baseline gap-6 py-5 first:pt-0 last:pb-0">
          <span className="w-28 shrink-0 text-5xl font-light tracking-[-0.04em] text-brand tabular-nums">{year}</span>
          <ul className="grid gap-1.5 text-lg leading-snug">
            {projects
              .filter((project) => project.year === year)
              .map((project) => (
                <li key={project.name}>
                  <bdi>{project.name}</bdi>
                </li>
              ))}
          </ul>
        </Appear>
      ))}
    </ol>
  );
}

/** The whole bar is the contract. The coloured part is what the partner wants. */
const PartnerShares = ({ partners }: { partners: (Partner & { chosen?: boolean })[] }) =>
  partners.length ? (
    <ul className="divide-y">
      {partners.map((partner, i) => (
        <Appear key={partner.name} order={i} className="grid gap-4 py-6 first:pt-0 last:pb-0">
          <div className="flex items-end justify-between gap-4">
            <div>
              <bdi className={cn("text-xl", !partner.usable && "text-muted-foreground")}>{partner.name}</bdi>
              <p className={cn("text-sm", partner.usable ? "text-success" : "text-danger")}>
                {describePartner(partner)}
              </p>
            </div>
            <span
              className={cn(
                "text-4xl font-light tracking-[-0.04em] tabular-nums",
                !partner.usable && "text-muted-foreground",
              )}
            >
              {pct(partner.share_pct)}
            </span>
          </div>
          <div className="grid gap-2">
            <span className="flex h-10 overflow-hidden rounded-md bg-accent" aria-hidden>
              <motion.span
                initial={{ width: 0 }}
                animate={{ width: `${partner.share_pct}%` }}
                transition={{ delay: 0.2, duration: 0.5, ease: "easeOut" }}
                className={partner.usable ? "bg-ask" : "bg-chart-2"}
              />
            </span>
            <span className="text-[0.8125rem] text-muted-foreground">
              {t("Wants {share} of the contract", { share: pct(partner.share_pct) })}
            </span>
          </div>
        </Appear>
      ))}
    </ul>
  ) : (
    <p className="text-muted-foreground">{t("No partner can cover it")}</p>
  );

/** A hundred bids like this one. The bright ones are those we would win. */
function HundredBids({ chance }: { chance: any }) {
  const wonCount = Math.round(chance.win_chance_pct);
  return (
    <div className="grid gap-6">
      <div className="grid grid-cols-[repeat(25,minmax(0,1fr))] gap-x-1 gap-y-2 @md:gap-x-1.5" aria-hidden>
        {Array.from({ length: 100 }, (_, i) => (
          <motion.span
            key={i}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: i * 0.004, duration: 0.2 }}
            className={cn("h-14 rounded-[2px] @2xl:h-16", i < wonCount ? "bg-ask" : "bg-accent")}
          />
        ))}
      </div>
      <p className="text-sm text-muted-foreground">
        {t("Similar projects we finished")}: {chance.similar_projects} ·{" "}
        {t("Estimate from {n} mock bids", { n: parseInt(chance.learned_from) })}
      </p>
    </div>
  );
}
