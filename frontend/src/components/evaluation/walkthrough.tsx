/** The business facts behind the advice, one slide at a time. You move with Next. Nothing moves by itself. */
import { ArrowLeft, ArrowRight, CircleCheck } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { AdviceBlock } from "@/components/evaluation/advice-block";
import { SlideFacts } from "@/components/evaluation/slide-facts";
import { Button } from "@/components/ui/button";
import type { Run, Step, Tender } from "@/lib/api";
import { getLang, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { buildSlides, type Slide, type Topic } from "@/lib/walkthrough";

const TONES = { good: "text-success", bad: "text-danger", warn: "text-warning", calm: "text-foreground" };
const STRIPE_TONES = { good: "text-go", bad: "text-stop", warn: "text-wait", calm: "text-ask" };
/** A gap that a partner covers is neither good nor bad. */
const toneOf = (slide: Slide) => (slide.covered ? "warn" : slide.tone);
const SLOW_START = [0.22, 1, 0.36, 1] as const;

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
  const slideDistance = 32 * direction * (getLang() === "ar" ? -1 : 1);
  return (
    <section
      data-testid="walkthrough"
      className="dark @container flex flex-col overflow-hidden rounded-4xl border bg-background text-foreground lg:h-[calc(100svh-17rem)] lg:max-h-[50rem] lg:min-h-[36rem]"
      aria-label={t("Walkthrough")}
    >
      <Progress slides={slides} index={index} goTo={goTo} />
      <AnimatePresence mode="wait" initial={false}>
        <motion.article
          key={slide.topic}
          initial={{ opacity: 0, x: slideDistance }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -slideDistance / 2 }}
          transition={{ duration: 0.28, ease: SLOW_START }}
          className="grid min-h-0 flex-1 grid-cols-1 gap-6 px-4 pt-6 pb-4 @2xl:grid-rows-1 @2xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] @2xl:px-6 @5xl:gap-8 @5xl:px-8"
          aria-live="polite"
        >
          {slide.topic === "advice" ? (
            <AdviceBlock label={slide.question} result={slide.facts} className="min-h-80">
              <Button
                size="lg"
                className="mt-7 h-auto min-h-11 max-w-full bg-ink py-2 whitespace-normal text-white hover:bg-ink/85"
                asChild
              >
                <a href={`#/runs/${run.id}/result`}>
                  {run.status === "waiting" ? t("See the full result and decide") : t("See the full result")}
                </a>
              </Button>
            </AdviceBlock>
          ) : (
            <Answer slide={slide} />
          )}
          <div
            className={cn(
              "@container flex min-h-0 rounded-2xl @2xl:overflow-y-auto",
              slide.topic !== "tender" && "bg-card p-4 @2xl:p-6",
            )}
          >
            <div className="my-auto w-full">
              {slide.topic === "advice" ? (
                <Recap
                  slides={slides.slice(0, -1)}
                  open={(topic) => goTo(slides.findIndex((s) => s.topic === topic))}
                />
              ) : (
                <SlideFacts slide={slide} />
              )}
            </div>
          </div>
        </motion.article>
      </AnimatePresence>
      <div className="flex items-center gap-2.5 px-4 pb-4 @2xl:px-6 @2xl:pb-6 @5xl:px-8">
        <Button variant="outline" size="lg" onClick={() => goTo(index - 1)} disabled={index === 0}>
          <ArrowLeft data-icon="inline-start" className="rtl:rotate-180" aria-hidden /> {t("Back")}
        </Button>
        <Button size="lg" onClick={() => goTo(index + 1)} disabled={isLast} className="min-w-28 max-sm:flex-1">
          {t("Next")} <ArrowRight data-icon="inline-end" className="rtl:rotate-180" aria-hidden />
        </Button>
      </div>
    </section>
  );
}

type ProgressProps = { slides: Slide[]; index: number; goTo: (index: number) => void };

/** Where you are. A slide you have seen keeps the colour of its answer, and the open one is a full block. */
const Progress = ({ slides, index, goTo }: ProgressProps) => (
  <nav className="px-4 pt-4 @2xl:px-6 @2xl:pt-6 @5xl:px-8" aria-label={t("Slides")}>
    <ol className="flex gap-1 @2xl:gap-1.5">
      {slides.map((slide, i) => (
        <li
          key={slide.topic}
          className={cn(
            "min-w-0 basis-0 transition-[flex-grow] duration-300 ease-out",
            i === index ? "grow-[1.6]" : "grow",
          )}
        >
          <button
            onClick={() => goTo(i)}
            aria-current={i === index ? "step" : undefined}
            aria-label={slide.name}
            className="group grid w-full gap-2 rounded-sm text-start outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-4 focus-visible:ring-offset-background"
          >
            <span
              className={cn(
                "block h-7 transition-opacity duration-300 @2xl:h-9",
                i <= index ? STRIPE_TONES[toneOf(slide)] : "text-chart-2 opacity-50",
                i === index ? "rounded-[3px] bg-current" : "stripes group-hover:opacity-100",
              )}
            />
            <span
              className={cn(
                "truncate text-[0.8125rem] @max-3xl:hidden",
                i === index ? "text-foreground" : "text-muted-foreground group-hover:text-foreground",
              )}
            >
              {slide.name}
            </span>
          </button>
        </li>
      ))}
    </ol>
    <p className="mt-2.5 flex justify-between text-[0.8125rem] @3xl:hidden">
      {slides[index].name}
      <span className="text-muted-foreground tabular-nums" dir="ltr">
        {index + 1} / {slides.length}
      </span>
    </p>
  </nav>
);

/** The question at the top, and its answer in one figure and one sentence. */
function Answer({ slide }: { slide: Slide }) {
  const [, count, all] = slide.figure.match(/^(\d+)( .+)$/) ?? [null, slide.figure, ""];
  return (
    <div className="@container flex flex-col justify-between gap-8 py-2 @2xl:py-3">
      <p className="text-xl leading-snug tracking-[-0.015em] text-muted-foreground @5xl:text-2xl">{slide.question}</p>
      <div>
        <p
          className={cn(
            "text-[clamp(5rem,38cqi,10rem)] leading-[0.9] font-extralight tracking-[-0.025em] whitespace-nowrap",
            TONES[toneOf(slide)],
          )}
        >
          {count}
          {all && <span className="text-[0.4em] tracking-[-0.03em]">{all}</span>}
        </p>
        <h2 className="mt-5 text-2xl leading-tight font-normal tracking-[-0.025em] text-pretty">{slide.headline}</h2>
        {slide.covered && (
          <p className="mt-3 inline-flex items-center gap-2 text-muted-foreground">
            <CircleCheck className="size-4" aria-hidden /> {t("A partner covers it")}
          </p>
        )}
      </div>
    </div>
  );
}

/** The last slide: the answers that led to the advice. */
const Recap = ({ slides, open }: { slides: Slide[]; open: (topic: Topic) => void }) => (
  <ul className="divide-y">
    {slides.map((slide) => (
      <li key={slide.topic}>
        <button
          onClick={() => open(slide.topic)}
          className="group flex w-full items-center gap-4 rounded-md py-2 text-start outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span
            className={cn(
              "w-20 shrink-0 text-2xl leading-none font-light tracking-[-0.04em] whitespace-nowrap tabular-nums",
              TONES[toneOf(slide)],
            )}
          >
            {slide.figure}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[0.9375rem] leading-snug underline-offset-4 group-hover:underline">
              {slide.name}
            </span>
            <span className="block text-[0.8125rem] leading-snug text-muted-foreground">
              {slide.headline} {slide.covered && `${t("A partner covers it")}.`}
            </span>
          </span>
        </button>
      </li>
    ))}
  </ul>
);
