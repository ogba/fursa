/** A small moving picture: a tender leaves Etimad, comes to Fursa, the agent checks it, and you decide. */
import { Check, FileText, Pause, Play, UserRound } from "lucide-react";
import { motion, useInView, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AppMark } from "@/components/shared/app-mark";
import { DecisionBlock } from "@/components/shared/badges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** The moments of the picture, and how many milliseconds each one stays. */
const MOMENTS = [
  ["look", 1500],
  ["found", 900],
  ["arrived", 1500],
  ["check-1", 1000],
  ["check-2", 1000],
  ["check-3", 1000],
  ["advice", 3200],
] as const;
const at = (name: (typeof MOMENTS)[number][0]) => MOMENTS.findIndex(([moment]) => moment === name);
const SLOW_START = [0.22, 1, 0.36, 1] as const;

export function TenderJourney() {
  const frame = useRef<HTMLDivElement>(null);
  const isVisible = useInView(frame, { amount: 0.4 });
  const isCalm = useReducedMotion();
  const [isPaused, setIsPaused] = useState(false);
  const [moment, setMoment] = useState(0);
  const now = isCalm ? at("advice") : moment;
  const isMoving = isVisible && !isPaused && !isCalm;

  useEffect(() => {
    if (!isMoving) return;
    const timer = setTimeout(() => setMoment((moment + 1) % MOMENTS.length), MOMENTS[moment][1]);
    return () => clearTimeout(timer);
  }, [isMoving, moment]);

  const checks = [t("Requirements"), t("Our company"), t("Cost and profit")];
  return (
    <section ref={frame} className="@container rounded-4xl border bg-card p-4 @3xl:p-6" data-testid="tender-journey">
      <div className="flex items-start gap-4 px-1 @3xl:px-0">
        <div className="flex-1">
          <h2 className="flex flex-wrap items-center gap-x-3 gap-y-1 text-2xl font-normal tracking-[-0.03em]">
            {t("From Etimad to your decision")} <Badge variant="outline">{t("Preview")}</Badge>
          </h2>
          <p className="mt-1.5 text-sm text-pretty text-muted-foreground">
            {t(
              "This shows the idea. Fursa does not collect tenders from Etimad yet, so add the file yourself for now.",
            )}
          </p>
        </div>
        {!isCalm && (
          <Button
            variant="outline"
            size="icon"
            onClick={() => setIsPaused(!isPaused)}
            aria-label={isPaused ? t("Play") : t("Pause")}
          >
            {isPaused ? <Play aria-hidden /> : <Pause aria-hidden />}
          </Button>
        )}
      </div>

      <ol className="mt-5 grid grid-cols-1 @3xl:grid-cols-[1fr_2.5rem_1fr_2.5rem_1fr_2.5rem_1fr] @5xl:grid-cols-[1fr_4rem_1fr_4rem_1fr_4rem_1fr]">
        <Station
          isOn={now < at("arrived")}
          logo={<img src="/logos/etimad.svg" alt="" className="size-9" />}
          name={t("Etimad")}
          text={t("A new tender is published")}
        >
          <TenderList isLooking={now === at("look")} hasLeft={now >= at("arrived")} />
        </Station>
        <Track isOn={now === at("found") || now === at("arrived")} />
        <Station
          isOn={now === at("arrived")}
          logo={<AppMark className="size-9" />}
          name={t("Fursa")}
          text={t("The document is read")}
        >
          <div className="grid h-full place-items-center rounded-lg border border-dashed border-input">
            {now >= at("arrived") && <Paper className="h-15 w-12" />}
          </div>
        </Station>
        <Track isOn={now === at("check-1")} />
        <Station
          isOn={now >= at("check-1") && now <= at("check-3")}
          logo={<Plate className="border border-ink bg-ink text-go dark:border-input">AI</Plate>}
          name={t("The agent")}
          text={t("It checks if we can win and earn")}
        >
          <ul className="grid h-full content-center gap-2.5">
            {checks.map((check, i) => {
              const turn = at("check-1") + i;
              return (
                <li
                  key={check}
                  className={cn(
                    "flex items-center gap-2.5 text-sm transition-colors duration-300",
                    now < turn && "text-muted-foreground",
                  )}
                >
                  <CheckMark state={now < turn ? "later" : now === turn ? "now" : "done"} />
                  {check}
                </li>
              );
            })}
          </ul>
        </Station>
        <Track isOn={now === at("advice")} />
        <Station
          isOn={now === at("advice")}
          logo={
            <Plate className="bg-ask text-ink">
              <UserRound className="size-5" strokeWidth={1.5} />
            </Plate>
          }
          name={t("You")}
          text={t("You get the advice and decide")}
        >
          <div className="grid h-full place-items-center rounded-lg border border-dashed border-input">
            {now === at("advice") && (
              <motion.span
                initial={{ opacity: 0, scale: 0.7 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.45, ease: SLOW_START }}
              >
                <DecisionBlock decision="bid" className="px-5 py-2.5 text-lg" />
              </motion.span>
            )}
          </div>
        </Station>
      </ol>
    </section>
  );
}

type StationProps = { isOn: boolean; logo: ReactNode; name: string; text: string; children: ReactNode };

const Station = ({ isOn, logo, name, text, children }: StationProps) => (
  <li
    className={cn(
      "grid grid-cols-2 items-center gap-4 rounded-2xl border bg-background p-4 @3xl:flex @3xl:flex-col @3xl:items-stretch transition-[border-color,box-shadow] duration-500",
      isOn && "border-brand shadow-[0_0_0_1px_var(--brand)]",
    )}
  >
    <div className="flex items-start gap-3">
      <span className="flex shrink-0" aria-hidden>
        {logo}
      </span>
      <div className="min-w-0">
        <p className="leading-snug font-medium">{name}</p>
        <p className="text-[0.8125rem] leading-snug text-pretty text-muted-foreground">{text}</p>
      </div>
    </div>
    <div className="h-24 @3xl:mt-auto" aria-hidden>
      {children}
    </div>
  </li>
);

/** The way between two stations. Stripes run over it while something moves. */
const Track = ({ isOn }: { isOn: boolean }) => (
  <li aria-hidden className="flex items-center justify-center @max-3xl:h-6 @max-3xl:rotate-90 rtl:@3xl:-scale-x-100">
    <span className="relative h-3 w-6 overflow-hidden @3xl:w-full">
      <span className="absolute inset-x-0 top-1/2 h-px bg-input" />
      {isOn && (
        <motion.span
          initial={{ x: "-100%" }}
          animate={{ x: "100%" }}
          transition={{ duration: 0.9, ease: "easeInOut" }}
          className="stripes absolute inset-0 -scale-x-100 text-brand"
        />
      )}
    </span>
  </li>
);

const Plate = ({ className, children }: { className?: string; children: ReactNode }) => (
  <span className={cn("grid size-9 place-items-center rounded-md text-sm font-medium", className)}>{children}</span>
);

/** The tender that travels. The same layoutId makes it fly from one place to the next. */
const Paper = ({ className }: { className?: string }) => (
  <motion.span
    layoutId="travelling-tender"
    transition={{ duration: 0.9, ease: SLOW_START }}
    className={cn("relative z-10 grid place-items-center rounded-md bg-go text-ink shadow-md", className)}
  >
    <FileText className="size-5" strokeWidth={1.5} />
  </motion.span>
);

/** Three tenders on Etimad. A line looks over them, and the middle one leaves. */
const TenderList = ({ isLooking, hasLeft }: { isLooking: boolean; hasLeft: boolean }) => (
  <div className="relative grid h-full grid-rows-3 gap-1.5">
    {[70, 85, 55].map((width, i) => (
      <div key={width} className="flex items-center gap-2.5 rounded-md border bg-card px-2">
        {i === 1 ? (
          <span className="grid size-6 shrink-0 place-items-center">{!hasLeft && <Paper className="size-6" />}</span>
        ) : (
          <span className="size-6 shrink-0 rounded-md bg-muted" />
        )}
        <span className="h-1.5 rounded-full bg-input" style={{ width: `${width}%` }} />
      </div>
    ))}
    {isLooking && (
      <motion.span
        initial={{ top: "0%" }}
        animate={{ top: ["0%", "100%", "50%"] }}
        transition={{ duration: 1.4, ease: "easeInOut" }}
        className="absolute inset-x-0 h-0.5 rounded-full bg-brand"
      />
    )}
  </div>
);

const CheckMark = ({ state }: { state: "later" | "now" | "done" }) => (
  <span
    className={cn(
      "grid size-5 shrink-0 place-items-center rounded-full border transition-colors duration-300",
      state === "done" && "border-transparent bg-go text-ink",
    )}
  >
    {state === "now" && <Spinner className="size-3 text-brand" />}
    {state === "done" && <Check className="size-3.5" />}
  </span>
);
