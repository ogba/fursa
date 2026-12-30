/** Small parts that every page uses. */
import { AlertTriangle, Check, Clock, Info, Loader, Play, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { analyse, useAction, type Decision, type RunStatus, type Settings, type ShortRun } from "../lib/api";
import { daysUntil, t, time, tx } from "../lib/i18n";
import * as words from "../lib/words";

type Tone = "good" | "info" | "warn" | "bad" | "calm";
const STATUS: Record<RunStatus, [LucideIcon, Tone]> = {
  running: [Loader, "info"],
  stopped: [AlertTriangle, "bad"],
  waiting: [Clock, "warn"],
  approved: [Check, "good"],
  rejected: [X, "calm"],
};
const ANSWER: Record<string, [LucideIcon, Tone]> = {
  met: [Check, "good"],
  met_by_partner: [Check, "info"],
  not_met: [X, "bad"],
  unclear: [AlertTriangle, "warn"],
};

/** Colour always comes with an icon and a word. */
const Badge = ({ look: [Icon, tone], children }: { look: [LucideIcon, Tone]; children: ReactNode }) => (
  <span className={`badge ${tone}`}>
    <Icon size={14} aria-hidden className={Icon === Loader ? "spin" : ""} />
    {children}
  </span>
);
export const Status = ({ is }: { is: RunStatus }) => <Badge look={STATUS[is]}>{words.status(is)}</Badge>;
export const Answer = ({ is }: { is: string }) => <Badge look={ANSWER[is] ?? ANSWER.unclear}>{words.answer(is)}</Badge>;
export const Verdict = ({ is }: { is: Decision }) => <b className={`verdict ${is}`}>{words.decision(is)}</b>;

export const Problem = ({ text }: { text: string }) =>
  text ? (
    <p className="notice bad" role="alert">
      <AlertTriangle size={18} aria-hidden />
      <span>{tx(text)}</span>
    </p>
  ) : null;
export const Note = ({ children, tone = "info" }: { children: ReactNode; tone?: Tone }) => (
  <div className={`notice ${tone}`}>
    <Info size={18} aria-hidden />
    <div>{children}</div>
  </div>
);
export const Loading = () => (
  <p className="quiet loading" role="status">
    <Loader size={16} className="spin" aria-hidden /> {t("Loading…")}
  </p>
);

/** The logo of the organisation, taken from the file itself. Without one, we show the first letters. */
export const Logo = ({ of, size = 52 }: { of: { logo?: string; agency: string }; size?: number }) => (
  <span className="orglogo" style={{ "--logo": `${size}px` } as CSSProperties} aria-hidden>
    {of.logo ? (
      <img src={of.logo} alt="" />
    ) : (
      <b style={{ fontSize: size * 0.36 }}>
        {of.agency
          .split(/\s+/)
          .slice(0, 2)
          .map((w) => w[0])
          .join("")
          .toUpperCase() || "?"}
      </b>
    )}
  </span>
);

export const Left = ({ until }: { until: string }) => {
  const n = daysUntil(until);
  return <small className={n <= 14 ? "soon" : ""}>{n < 0 ? t("Closed") : t("Days left: {n}", { n })}</small>;
};

/** One analysis in a list, with links to its result and its steps. */
export const RunLine = ({ run: r, name }: { run: ShortRun; name?: string }) => (
  <li>
    <div className="what">
      {name && <b>{name}</b>}
      <span>{r.decision ? <Verdict is={r.decision} /> : <span className="quiet">{t("No result")}</span>}</span>
      <small>
        {t("Analysis {n}", { n: r.number })} · {time(r.created_at)}
      </small>
    </div>
    <Status is={r.status} />
    <span className="links">
      {r.decision && <a href={`#/runs/${r.id}/result`}>{t("Result")}</a>}
      <a href={`#/runs/${r.id}/steps`}>{t("Steps")}</a>
    </span>
  </li>
);

export function Title({
  children,
  note,
  side,
  logo,
}: {
  children: ReactNode;
  note?: ReactNode;
  side?: ReactNode;
  logo?: { logo?: string; agency: string };
}) {
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${head.current?.textContent} · ${t("Fursa")}`;
  }); // the browser tab names the page
  return (
    <header className="title">
      {logo && <Logo of={logo} size={64} />}
      <div>
        <h1 ref={head}>{children}</h1>
        {note && <p className="lead">{note}</p>}
      </div>
      {side && <div className="buttons">{side}</div>}
    </header>
  );
}

/** Where you are: choose, watch, decide. */
export function Steps({ now }: { now: 1 | 2 | 3 | 4 }) {
  const names = [t("Choose a tender"), t("Watch the agent"), t("You decide")];
  return (
    <ol className="steps">
      {names.map((name, i) => (
        <li
          key={name}
          className={i + 1 < now ? "done" : i + 1 === now ? "now" : ""}
          aria-current={i + 1 === now ? "step" : undefined}
        >
          <span>{i + 1 < now ? <Check size={15} aria-hidden /> : i + 1}</span>
          {name}
        </li>
      ))}
    </ol>
  );
}

/** The same button starts the first analysis and every later one. */
export function Analyse({ tender, settings, again }: { tender: string; settings: Settings | null; again?: boolean }) {
  const { busy, error, run } = useAction();
  return (
    <>
      <button
        className={again ? "" : "main"}
        disabled={busy || !settings}
        onClick={() => run(() => analyse(tender, settings?.live_ready ? "live" : "offline"))}
      >
        <Play size={17} aria-hidden className="turn" /> {again ? t("Analyse again") : t("Start the agent")}
      </button>
      <Problem text={error} />
    </>
  );
}

export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    box.current?.showModal();
  }, []);
  return (
    <dialog ref={box} onClose={close} aria-label={title}>
      <h2>{title}</h2>
      {children}
    </dialog>
  );
}
