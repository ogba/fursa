/** The black stage of the first page: the tenders that need you now, one at a time. */
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { AnimatePresence, animate, motion, useReducedMotion } from "motion/react";
import { useEffect, useState, type ReactNode } from "react";
import { AdviceBlock } from "@/components/evaluation/advice-block";
import { DECISION_LOOKS } from "@/components/shared/badges";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { StartAgentButton } from "@/components/shared/start-agent-button";
import { StripeNav } from "@/components/shared/stripe-nav";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useData, type Run, type Settings, type Tender } from "@/lib/api";
import { both, day, daysUntil, getLang, num, sar, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const MOST_TENDERS = 7;
const SLOW_START = [0.22, 1, 0.36, 1] as const;

const isOpen = (tender: Tender) => !tender.closing || daysUntil(tender.closing) >= 0;
const byClosing = (a: Tender, b: Tender) => (a.closing ?? "9").localeCompare(b.closing ?? "9");

/** First the ones that wait for your decision, then the ones that nobody checked. The next to close comes first. */
function tendersThatNeedYou(tenders: Tender[]) {
  const open = tenders.filter(isOpen).sort(byClosing);
  const waiting = open.filter((tender) => tender.runs[0]?.status === "waiting");
  const unchecked = open.filter((tender) => !tender.runs.length);
  return [...waiting, ...unchecked].slice(0, MOST_TENDERS);
}

export function TenderStage({ tenders, settings }: { tenders: Tender[]; settings: Settings | null }) {
  const needed = tendersThatNeedYou(tenders);
  const [{ index, direction }, setPosition] = useState({ index: 0, direction: 1 });
  const tender = needed[index];
  const goTo = (next: number) => setPosition({ index: next, direction: next > index ? 1 : -1 });
  const slideDistance = 32 * direction * (getLang() === "ar" ? -1 : 1);

  return (
    <section
      data-testid="tender-stage"
      aria-label={t("What needs you now")}
      className="dark @container overflow-hidden rounded-4xl border bg-background text-foreground"
    >
      {tender ? (
        <>
          <StripeNav
            label={t("What needs you now")}
            index={index}
            goTo={goTo}
            items={needed.map((x) => ({
              key: x.id,
              name: both(x, "agency"),
              color: x.runs[0]?.decision ? DECISION_LOOKS[x.runs[0].decision].stripe : "text-chart-2",
            }))}
          />
          <AnimatePresence mode="wait" initial={false}>
            <motion.article
              key={tender.id}
              initial={{ opacity: 0, x: slideDistance }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -slideDistance / 2 }}
              transition={{ duration: 0.28, ease: SLOW_START }}
              className="grid grid-cols-1 gap-6 px-4 py-6 @3xl:min-h-[25rem] @3xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] @3xl:px-6 @5xl:gap-10 @5xl:px-8"
              aria-live="polite"
            >
              <AboutTender tender={tender}>
                {needed.length > 1 && (
                  <>
                    <Button
                      variant="outline"
                      size="icon-lg"
                      onClick={() => goTo(index - 1)}
                      disabled={index === 0}
                      aria-label={t("Back")}
                    >
                      <ArrowLeft className="rtl:rotate-180" aria-hidden />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon-lg"
                      onClick={() => goTo(index + 1)}
                      disabled={index === needed.length - 1}
                      aria-label={t("Next")}
                    >
                      <ArrowRight className="rtl:rotate-180" aria-hidden />
                    </Button>
                  </>
                )}
              </AboutTender>
              {tender.runs[0] ? (
                <Advice tender={tender} />
              ) : (
                <NotChecked>
                  <StartAgentButton tenderId={tender.id} settings={settings} size="lg" className="mt-6" />
                </NotChecked>
              )}
            </motion.article>
          </AnimatePresence>
        </>
      ) : (
        <p className="flex items-center gap-3 px-4 py-12 text-2xl font-light tracking-[-0.025em] @3xl:px-8">
          <Check className="size-7 text-success" strokeWidth={1.5} aria-hidden /> {t("Nothing waits for you.")}
        </p>
      )}
      <Totals tenders={tenders} />
    </section>
  );
}

function AboutTender({ tender, children }: { tender: Tender; children: ReactNode }) {
  const daysLeft = tender.closing && daysUntil(tender.closing);
  return (
    <div className="@container flex flex-col">
      <div className="flex items-center gap-3.5">
        <motion.span
          initial={{ opacity: 0, scale: 0.8 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.08, duration: 0.4, ease: SLOW_START }}
          className="flex"
        >
          <OrganizationLogo of={tender} className="size-16 rounded-xl p-2" />
        </motion.span>
        <div className="min-w-0">
          <p className="text-lg leading-snug">{both(tender, "agency")}</p>
          <p className="text-sm text-muted-foreground">
            {[tender.sector && both(tender, "sector"), tender.practice && t("Example tender")]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      </div>
      <h2 className="mt-6 text-[clamp(1.875rem,7cqi,3.25rem)] leading-[1.05] font-light tracking-[-0.03em] text-balance">
        <a
          href={`#/tenders/${tender.id}`}
          className="rounded-sm decoration-1 underline-offset-8 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          {both(tender, "title")}
        </a>
      </h2>
      {tender.short && <p className="mt-3 max-w-[34rem] text-muted-foreground">{both(tender, "short")}</p>}
      <div className="mt-auto flex flex-wrap items-end justify-between gap-x-6 gap-y-5 pt-7">
        <dl className="flex flex-wrap gap-x-9 gap-y-4">
          <BigFact name={t("Value")}>{tender.value ? sar(tender.value) : t("Not written")}</BigFact>
          {typeof daysLeft === "number" && (
            <BigFact name={t("Closes on {day}", { day: day(tender.closing!) })}>
              {t("{n} days left", { n: daysLeft })}
            </BigFact>
          )}
        </dl>
        <div className="flex gap-2">{children}</div>
      </div>
    </div>
  );
}

const BigFact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div>
    <dt className="text-[0.8125rem] text-muted-foreground">{name}</dt>
    <dd className="mt-1.5 text-2xl leading-none font-light tracking-[-0.03em] whitespace-nowrap tabular-nums">
      {children}
    </dd>
  </div>
);

/** The advice of the last analysis, in its colour. The list does not have the reason, so we load the analysis. */
function Advice({ tender }: { tender: Tender }) {
  const { id } = tender.runs[0];
  const { data: run } = useData<Run>(`/runs/${id}`);
  if (!run?.result) return <Skeleton className="min-h-72 rounded-2xl" />;
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.35, ease: SLOW_START }}
      className="flex"
    >
      <AdviceBlock label={t("The agent's advice")} result={run.result} isSmall className="min-h-72 w-full">
        <Button
          size="lg"
          className="mt-6 h-auto min-h-11 max-w-full bg-ink py-2 whitespace-normal text-white hover:bg-ink/85"
          asChild
        >
          <a href={`#/runs/${id}/result`}>
            {t("See why and decide")} <ArrowRight data-icon="inline-end" className="rtl:rotate-180" aria-hidden />
          </a>
        </Button>
      </AdviceBlock>
    </motion.div>
  );
}

const NotChecked = ({ children }: { children: ReactNode }) => (
  <div className="flex min-h-72 flex-col rounded-2xl border border-dashed border-input p-6 @5xl:p-8">
    <p className="text-[0.9375rem] text-muted-foreground">{t("The agent's advice")}</p>
    <div className="mt-auto pt-10">
      <p className="text-4xl leading-tight font-light tracking-[-0.03em]">{t("Not checked yet")}</p>
      <p className="mt-3 text-muted-foreground">
        {t("The agent reads this document, then checks our people, certificates and costs.")}
      </p>
      {children}
    </div>
  </div>
);

/** Four numbers about all tenders. */
function Totals({ tenders }: { tenders: Tender[] }) {
  const open = tenders.filter(isOpen);
  const totalValue = open.reduce((sum, tender) => sum + (tender.value ?? 0), 0);
  const waiting = tenders.filter((tender) => tender.runs[0]?.status === "waiting").length;
  const nextToClose = open.filter((tender) => tender.closing).sort(byClosing)[0];
  return (
    <dl className="grid grid-cols-2 gap-px border-t bg-border @3xl:grid-cols-4">
      <Total name={t("Waiting for your decision")} isImportant={waiting > 0}>
        <CountUp to={waiting} />
      </Total>
      <Total name={t("Open tenders")}>
        <CountUp to={open.length} />
      </Total>
      <Total name={t("Value of the open tenders")}>
        <CountUp to={totalValue} format={sar} />
      </Total>
      <Total name={t("Next to close")}>{nextToClose ? day(nextToClose.closing!) : "–"}</Total>
    </dl>
  );
}

const Total = ({ name, isImportant, children }: { name: string; isImportant?: boolean; children: ReactNode }) => (
  <div className="bg-card px-4 py-4 @3xl:px-6 @3xl:py-5">
    <dt className="text-[0.8125rem] text-muted-foreground">{name}</dt>
    <dd
      className={cn(
        "mt-2 text-xl leading-none font-light tracking-[-0.03em] whitespace-nowrap tabular-nums @3xl:text-[1.75rem]",
        isImportant && "text-go",
      )}
    >
      {children}
    </dd>
  </div>
);

/** A number that counts up once, when the page opens. */
function CountUp({ to, format = num }: { to: number; format?: (n: number) => string }) {
  const isCalm = useReducedMotion();
  const [shown, setShown] = useState(isCalm ? to : 0);
  useEffect(() => {
    if (isCalm) return setShown(to);
    const counting = animate(0, to, { duration: 0.9, ease: SLOW_START, onUpdate: (n) => setShown(Math.round(n)) });
    return () => counting.stop();
  }, [to, isCalm]);
  return format(shown);
}
