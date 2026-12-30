/** Every step of the agent, in plain words. Open one to see the exact request and answer. */
import { AlertTriangle, Check, Loader, Minus, RotateCcw, UserCheck } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { Step } from "../lib/api";
import { t, tx } from "../lib/i18n";
import * as words from "../lib/words";

export default function Timeline({ steps, working }: { steps: Step[]; working: boolean }) {
  const now = steps.findLast((s) => s.kind === "node")?.node;
  const box = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (working && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [steps.length, working]); // follow the newest step
  const line = (s: Step, icon: ReactNode, tone: string, body: ReactNode) => (
    <li key={s.id}>
      <span className={`dot ${tone}`}>{icon}</span>
      <div>{body}</div>
    </li>
  );
  return (
    <ol ref={box} className={`timeline ${working ? "following" : ""}`} tabIndex={working ? 0 : undefined}>
      {steps.map((s) => {
        if (s.kind === "tool_call") {
          if (steps.some((r) => r.kind === "tool_call" && r.call === s.call && r.id > s.id)) return null; // it was tried again after a stop
          const done = steps.find((r) => r.kind === "tool_result" && r.call === s.call);
          const found = done && words.found(s.tool, done.result);
          const Icon = done ? (found!.ok ? Check : AlertTriangle) : working ? Loader : Minus;
          const icon = <Icon size={15} className={Icon === Loader ? "spin" : ""} aria-hidden />;
          return line(
            s,
            icon,
            !done ? "info" : found!.ok ? "good" : "warn",
            <>
              <b>
                {words.tool(s.tool)}
                {s.args.requirement_id && (
                  <>
                    {" "}
                    · <bdi>{s.args.requirement_id}</bdi>
                  </>
                )}
              </b>
              <p className="why">{tx(s.why)}</p>
              {found && <p>{found.text}</p>}
              {done && (
                <details>
                  <summary>
                    <code dir="ltr">
                      MCP · {s.tool} · {done.seconds} s
                    </code>
                  </summary>
                  <small>{t("The agent sent")}</small>
                  <pre dir="ltr">{JSON.stringify(s.args, null, 1)}</pre>
                  <small>{t("The tool answered")}</small>
                  <pre dir="ltr">{JSON.stringify(done.result, null, 1)}</pre>
                </details>
              )}
            </>,
          );
        }
        if (s.kind === "returned")
          return line(
            s,
            <RotateCcw size={15} aria-hidden />,
            "warn",
            <>
              <b>{t("The answer was sent back")}</b>
              <ul>
                {s.problems.map((p: string) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </>,
          );
        if (s.kind === "accepted")
          return line(
            s,
            <Check size={15} aria-hidden />,
            "good",
            <>
              <b>{t("The answer passed all checks")}</b>
              <p>{t("Advice: {advice}", { advice: words.decision(s.decision) })}</p>
            </>,
          );
        if (s.kind === "stopped")
          return line(
            s,
            <AlertTriangle size={15} aria-hidden />,
            "warn",
            <>
              <b>{t("Stopped")}</b>
              <p>{tx(s.message)}</p>
            </>,
          );
        if (s.kind === "decision")
          return line(
            s,
            <UserCheck size={15} aria-hidden />,
            "info",
            <>
              <b>
                {
                  {
                    approve: t("You agreed"),
                    reject: t("You disagreed"),
                    look_again: t("You asked the agent to look again"),
                  }[s.action as string]
                }
              </b>
              {s.note && (
                <p>
                  <bdi>{s.note}</bdi>
                </p>
              )}
            </>,
          );
        return null;
      })}
      {working && now !== "use_tools" && (
        <li role="status">
          <span className="dot info">
            <Loader size={15} className="spin" aria-hidden />
          </span>
          <div>
            <b>{now === "check" ? t("Checking the answer…") : t("Thinking about the next step…")}</b>
          </div>
        </li>
      )}
    </ol>
  );
}
