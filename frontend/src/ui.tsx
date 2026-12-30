/** Small parts that every page uses. */
import { AlertTriangle, Ban, Check, ChevronRight, Circle, Clock, Info, Loader, Minus, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { getLang, t, tx } from "./i18n";
import { stateName, type State } from "./lib/journey";
import * as words from "./words";

type Tone = "good" | "info" | "warn" | "bad" | "calm";

const STATES: Record<State, [LucideIcon, Tone]> = {
  done: [Check, "good"], active: [Loader, "info"], attention: [AlertTriangle, "warn"], failed: [X, "bad"],
  pending: [Circle, "calm"], waiting: [Clock, "warn"], blocked: [Ban, "warn"], skipped: [Minus, "calm"],
};
const STATUS: Record<string, State> = { running: "active", interrupted: "attention", failed: "failed", draft: "done", pending: "waiting", approved: "done", rejected: "failed" };
const ANSWER: Record<string, State> = { met: "done", met_by_partner: "done", not_met: "failed", unclear: "blocked" };

/** Colour always comes with an icon and a word. */
export function Badge({ state, tone, children }: { state: State; tone?: Tone; children: ReactNode }) {
  const [Icon, usual] = STATES[state];
  return <span className={`badge ${tone ?? usual}`}><Icon size={14} aria-hidden className={state === "active" ? "spin" : ""} />{children}</span>;
}
/** The word is hidden but read aloud. Use "plain" where the word is already on the screen. */
export const StateIcon = ({ state, plain }: { state: State; plain?: boolean }) => { const [Icon, tone] = STATES[state]; return <span className={`state ${tone}`}><Icon size={15} strokeWidth={2.5} aria-hidden className={state === "active" ? "spin" : ""} />{!plain && <span className="sr">{stateName(state)}: </span>}</span>; };
export const StateBadge = ({ state }: { state: State }) => <Badge state={state}>{stateName(state)}</Badge>;
export const Status = ({ is, advice }: { is: string; advice?: string | null }) => <Badge state={STATUS[is]} tone={is === "draft" ? "info" : undefined}>{words.status(is, advice)}</Badge>;
export const Answer = ({ is }: { is: string }) => <Badge state={ANSWER[is]} tone={is === "met_by_partner" ? "info" : undefined}>{words.answer(is)}</Badge>;
export const Verdict = ({ is }: { is?: string | null }) => is ? <b className={`verdict ${is}`}>{words.decision(is)}</b> : <span className="quiet">{t("Not yet")}</span>;

export const Arabic = ({ children }: { children: ReactNode }) => <span dir="auto" lang="ar">{children}</span>;
/** Words that keep their own direction, such as names and source text. */
export const Own = ({ children }: { children: ReactNode }) => <bdi>{children}</bdi>;

export function TenderName({ of }: { of: { title: string; agency: string; title_en?: string | null; agency_en?: string | null } }) {
  return getLang() === "en" && of.title_en ? <span dir="ltr" lang="en">{of.title_en}</span> : <Arabic>{of.title}</Arabic>;
}
export const Agency = ({ of }: { of: Parameters<typeof words.agencyOf>[0] }) => <Own>{words.agencyOf(of)}</Own>;

export const Problem = ({ text }: { text: string }) => text ? <p className="notice bad" role="alert"><AlertTriangle size={18} aria-hidden /><span>{tx(text)}</span></p> : null;
export const Note = ({ children, tone = "info" }: { children: ReactNode; tone?: Tone }) => <div className={`notice ${tone}`}><Info size={18} aria-hidden /><div>{children}</div></div>;
export const Loading = () => <p className="quiet loading" role="status"><Loader size={16} className="spin" aria-hidden /> {t("Loading…")}</p>;
export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => <div className="empty"><h2>{title}</h2>{children}</div>;

/** Where a text comes from: real, simulated, or uploaded. */
export const Source = ({ of }: { of: "real" | "simulated" | "uploaded" | "what-if" }) =>
  <span className={`source ${of}`}>{{ real: t("Real public data"), simulated: t("Simulated for the demo"), uploaded: t("Uploaded by your team"), "what-if": t("Added for this version") }[of]}</span>;

/** A short explanation behind a small question mark. It opens with a click, so it also works on a phone. */
export const Tip = ({ label, children }: { label: string; children: ReactNode }) => <details className="tip"><summary aria-label={label}>?</summary><span>{children}</span></details>;

export function Title({ children, note, side, crumbs = [] }: { children: ReactNode; note?: ReactNode; side?: ReactNode; crumbs?: [string, string][] }) {
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => { const name = head.current?.textContent; document.title = `${name} · ${t("Fursa")}`; });  // the browser tab names the page
  return <header className="title">
    {crumbs.length > 0 && <nav className="crumbs" aria-label={t("You are here")}>{crumbs.map(([name, href]) => <span key={href}><a href={href}>{name}</a><ChevronRight size={14} aria-hidden className="turn" /></span>)}</nav>}
    <div className="titlerow"><div><h1 ref={head}>{children}</h1>{note && <div className="lead">{note}</div>}</div>{side && <div className="side">{side}</div>}</div>
  </header>;
}

/** A page or a record that does not exist. */
export const NotFound = ({ text }: { text: string }) => <><Title>{t("Page not found")}</Title><Problem text={text} /><p><a className="button main" href="#/">{t("Go to the overview")}</a></p></>;

export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  return <dialog ref={box} onClose={close} aria-label={title}>
    <button className="icon close" aria-label={t("Close")} onClick={() => box.current?.close()}><X size={18} aria-hidden /></button>{children}
  </dialog>;
}
