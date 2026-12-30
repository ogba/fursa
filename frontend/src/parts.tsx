import type { ReactNode } from "react";
import { DECISIONS, STATUSES } from "./words";

export const Arabic = ({ children }: { children: ReactNode }) => <span dir="auto" lang="ar">{children}</span>;
export const Status = ({ is }: { is: string }) => <span className={`tag ${is}`}>{STATUSES[is]}</span>;
export const Verdict = ({ is }: { is?: string | null }) => is ? <b className={`verdict ${is}`}>{DECISIONS[is]}</b> : <span className="quiet">No answer yet</span>;
export const Problem = ({ text }: { text: string }) => text ? <p className="problem" role="alert">{text}</p> : null;
export const Loading = () => <p className="quiet" role="status">Loading…</p>;
export const Source = ({ of }: { of: "real" | "simulated" | "uploaded" | "what-if" }) =>
  <span className={`source ${of}`}>{{ real: "Real public data", simulated: "Simulated for the demo", uploaded: "Uploaded", "what-if": "Added for this version" }[of]}</span>;

export function Title({ children, note, side }: { children: ReactNode; note?: ReactNode; side?: ReactNode }) {
  return <header className="title"><div><h1>{children}</h1>{note && <p>{note}</p>}</div>{side}</header>;
}

/** A row in a table that opens a page, also with the keyboard. */
export const open = (hash: string) => ({ onClick: () => { location.hash = hash; } });
