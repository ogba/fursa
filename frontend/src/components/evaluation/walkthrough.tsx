/** The business facts behind the advice, one slide at a time. You move with Next. Nothing moves by itself. */
import { ArrowLeft, ArrowRight, CircleCheck, CircleX, Minus } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { MarginChart, PriceToProfitChart } from "@/components/charts/money-charts";
import { CertificateList, PartnerList, ProjectList, RequirementTexts, TeamList } from "@/components/evaluation/facts";
import { Button } from "@/components/ui/button";
import type { Run, Step, Tender } from "@/lib/api";
import { getLang, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { buildSlides, type Slide, type Topic } from "@/lib/walkthrough";

const TONES = { good: "text-success", bad: "text-danger", warn: "text-warning", calm: "text-foreground" };

export function Walkthrough({ run, tender, events }: { run: Run; tender: Tender; events: Step[] }) {
  const slides = useMemo(() => buildSlides(events, run, tender), [events, run, tender]);
  const [position, setPosition] = useState({ index: 0, direction: 1 });
  const { index, direction } = position;
  const slide = slides[index];
  const isLast = index === slides.length - 1;
  const goTo = (next: number) =>
    slides[next] && setPosition((now) => ({ index: next, direction: next > now.index ? 1 : -1 }));

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const isBusyElsewhere = (event.target as HTMLElement).closest("input, textarea, [role=dialog], [role=tablist]");
      if (isBusyElsewhere || event.altKey || event.ctrlKey || event.metaKey) return;
      const forward = getLang() === "ar" ? "ArrowLeft" : "ArrowRight";
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") goTo(index + (event.key === forward ? 1 : -1));
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });

  if (!slide) return <p className="text-sm text-muted-foreground">{t("No result")}</p>;
  const slideDistance = 28 * direction * (getLang() === "ar" ? -1 : 1);
  return (
    <section
      data-testid="walkthrough"
      className="@container flex min-h-[28rem] flex-1 flex-col overflow-hidden rounded-2xl border lg:max-h-[46rem]"
      aria-label={t("Walkthrough")}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.article
          key={slide.topic}
          initial={{ opacity: 0, x: slideDistance }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -slideDistance / 2 }}
          transition={{ duration: 0.2, ease: "easeOut" }}
          className="grid min-h-0 flex-1 content-center gap-8 px-6 py-8 sm:px-10 @2xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] @2xl:content-stretch @2xl:gap-8 @2xl:px-8 @5xl:gap-14 @5xl:px-14 @2xl:py-2.5"
          aria-live="polite"
        >
          <div className="self-center">
            <p className="text-[0.9375rem] text-muted-foreground">{slide.question}</p>
            <p
              className={cn(
                "mt-2 font-semibold tracking-[-0.04em] text-balance",
                slide.topic === "advice" ? "text-4xl leading-tight" : "text-6xl leading-none",
                TONES[slide.tone],
              )}
            >
              {slide.figure}
            </p>
            <h2 className="mt-4 text-xl leading-snug font-medium tracking-[-0.015em] text-pretty">{slide.headline}</h2>
            {slide.covered && (
              <p className="mt-3 inline-flex items-center gap-1.5 text-sm text-success">
                <CircleCheck className="size-4" aria-hidden /> {t("A partner covers it")}
              </p>
            )}
            {slide.topic === "advice" && (
              <Button size="lg" className="mt-6" asChild>
                <a href={`#/runs/${run.id}/result`}>
                  {run.status === "waiting" ? t("See the full result and decide") : t("See the full result")}
                </a>
              </Button>
            )}
          </div>
          <div className="flex min-h-0 @2xl:overflow-y-auto @2xl:border-s @2xl:ps-8 @5xl:ps-14">
            <div className="my-auto w-full py-1">
              {slide.topic === "advice" ? (
                <Recap
                  slides={slides.slice(1, -1)}
                  open={(topic) => goTo(slides.findIndex((s) => s.topic === topic))}
                />
              ) : (
                <SlideFacts slide={slide} />
              )}
            </div>
          </div>
        </motion.article>
      </AnimatePresence>
      <nav className="flex items-center gap-3 border-t px-3 py-3 sm:px-5" aria-label={t("Slides")}>
        <Button
          variant="outline"
          size="icon-lg"
          onClick={() => goTo(index - 1)}
          disabled={index === 0}
          aria-label={t("Back")}
        >
          <ArrowLeft className="rtl:rotate-180" aria-hidden />
        </Button>
        <ol className="flex min-w-0 flex-1 justify-center gap-1">
          {slides.map((s, i) => (
            <li key={s.topic} className="min-w-0 @max-2xl:flex-1">
              <button
                onClick={() => goTo(i)}
                aria-current={i === index ? "step" : undefined}
                aria-label={s.name}
                className={cn(
                  "w-full truncate rounded-md px-2.5 py-1.5 text-[0.8125rem] outline-none focus-visible:ring-2 focus-visible:ring-ring @max-2xl:px-0",
                  i === index
                    ? "font-medium text-foreground @2xl:bg-accent"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <span className="@max-2xl:hidden">{s.name}</span>
                <span
                  className={cn("block h-1 rounded-full @2xl:hidden", i <= index ? "bg-foreground" : "bg-border")}
                />
              </button>
            </li>
          ))}
        </ol>
        <Button size="lg" onClick={() => goTo(index + 1)} disabled={isLast} className="min-w-24">
          {t("Next")} <ArrowRight data-icon="inline-end" className="rtl:rotate-180" aria-hidden />
        </Button>
      </nav>
    </section>
  );
}

function SlideFacts({ slide }: { slide: Slide }) {
  const { facts } = slide;
  switch (slide.topic) {
    case "tender":
      return <RequirementTexts requirements={facts.needs} />;
    case "certificates":
      return <CertificateList certificates={facts} />;
    case "people":
      return <TeamList roles={facts} />;
    case "projects":
      return <ProjectList projects={facts} />;
    case "partner":
      return <PartnerList partners={facts} />;
    case "profit":
      return (
        <div className="grid gap-4">
          <PriceToProfitChart cost={facts.cost} size="compact" />
          {facts.ways.length > 0 && (
            <MarginChart ways={facts.ways} minimum={facts.cost.minimum_margin_pct} size="compact" />
          )}
        </div>
      );
    case "chance":
      return <HundredBids chance={facts} />;
    default:
      return null;
  }
}

/** A hundred bids like this one. The full ones are those we would win. */
function HundredBids({ chance }: { chance: any }) {
  const wonCount = Math.round(chance.win_chance_pct);
  return (
    <div className="grid justify-items-start gap-6">
      <div className="grid grid-cols-10 gap-2" aria-hidden>
        {Array.from({ length: 100 }, (_, i) => (
          <motion.span
            key={i}
            initial={{ opacity: 0, scale: 0.6 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: i * 0.003, duration: 0.2 }}
            className={cn("size-4 rounded-full sm:size-5", i < wonCount ? "bg-brand" : "bg-muted ring-1 ring-border")}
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

/** The last slide: the answers that led to the advice. */
const Recap = ({ slides, open }: { slides: Slide[]; open: (topic: Topic) => void }) => (
  <ul className="-mx-3 divide-y">
    {slides.map((slide) => {
      const isGood = slide.tone === "good" || slide.covered;
      const Icon = slide.tone === "calm" ? Minus : isGood ? CircleCheck : CircleX;
      const color = slide.tone === "calm" ? "text-muted-foreground" : isGood ? "text-success" : "text-danger";
      return (
        <li key={slide.topic}>
          <button
            onClick={() => open(slide.topic)}
            className="flex w-full items-center gap-3 rounded-md px-3 py-2 text-start outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Icon className={cn("size-[1.125rem] shrink-0", color)} aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium">{slide.name}</span>
              <span className="block text-[0.8125rem] text-muted-foreground">
                {slide.headline} {slide.covered && `${t("A partner covers it")}.`}
              </span>
            </span>
            <span className="text-sm font-semibold tabular-nums">{slide.figure}</span>
          </button>
        </li>
      );
    })}
  </ul>
);
