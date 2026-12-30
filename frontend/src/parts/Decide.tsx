/** Your decision: agree, disagree, or ask the agent to look again. */
import { useState } from "react";
import { api, useAction, type Run } from "../lib/api";
import { own, t, time } from "../lib/i18n";
import { Note, Problem } from "./ui";
import * as words from "../lib/words";

export default function Decide({ run, setRun }: { run: Run; setRun: (r: Run) => void }) {
  const [asking, setAsking] = useState<"" | "reject" | "look_again">("");
  const [note, setNote] = useState("");
  const { busy, error, run: act } = useAction();
  const send = (action: string) =>
    act(async () => {
      const next = await api<Run>(`/runs/${run.id}/decide`, "POST", { action, note });
      setAsking("");
      setNote("");
      setRun(next);
      if (action === "look_again") location.hash = `#/runs/${run.id}/steps`;
    });
  const last = run.decisions.at(-1);
  if (run.status !== "waiting")
    return last && last.action !== "look_again" ? (
      <section className="card" role="status">
        <h2>
          {last.action === "approve"
            ? words.agree(run.result.decision, run.result.cost?.lowest_good_price)
            : t("You disagreed")}
        </h2>
        {last.note && (
          <p>
            <bdi>{last.note}</bdi>
          </p>
        )}
        <p className="quiet">{time(last.at)}</p>
      </section>
    ) : null;
  return (
    <section className="card decide">
      <h2>{t("You decide")}</h2>
      <p>{t("The agent only gives advice. It never sends anything.")}</p>
      <button className="main" disabled={busy} onClick={() => send("approve")}>
        {words.agree(run.result.decision, run.result.cost?.lowest_good_price)}
      </button>
      <button aria-expanded={asking === "reject"} onClick={() => setAsking(asking === "reject" ? "" : "reject")}>
        {t("Disagree")}
      </button>
      <button
        aria-expanded={asking === "look_again"}
        onClick={() => setAsking(asking === "look_again" ? "" : "look_again")}
      >
        {t("Ask the agent to look again")}
      </button>
      {asking && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(asking);
          }}
        >
          <label>
            {asking === "reject" ? t("Why do you disagree?") : t("What should it look at?")}
            <textarea
              rows={3}
              maxLength={1000}
              required
              autoFocus
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={asking === "look_again" ? t("For example: how can a bidder use a partner?") : ""}
            />
          </label>
          {asking === "look_again" && run.mode === "offline" && (
            <Note>
              {t(
                "The built-in rules can't answer in words. They search the rulebook with your question and compare the costs again.",
              )}
            </Note>
          )}
          <button className="main" disabled={busy || !note.trim()}>
            {own(t("Send"))}
          </button>
        </form>
      )}
      <Problem text={error} />
    </section>
  );
}
