/** Your decision: agree, disagree, or ask the agent to look again. */
import { useState } from "react";
import { toast } from "sonner";
import { ErrorMessage } from "@/components/shared/feedback";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { api, useAction, type Run } from "@/lib/api";
import { t, time } from "@/lib/i18n";
import * as words from "@/lib/words";

type ActionWithNote = "reject" | "look_again";
type Props = { run: Run; setRun: (run: Run) => void };

export function DecisionPanel({ run, setRun }: Props) {
  const [dialog, setDialog] = useState<ActionWithNote | null>(null);
  const { busy, error, run: act } = useAction();
  const agreeText = words.agree(run.result.decision, run.result.cost?.lowest_good_price);

  const send = (action: "approve" | ActionWithNote, note = "") =>
    act(async () => {
      const updatedRun = await api<Run>(`/runs/${run.id}/decide`, "POST", { action, note });
      setDialog(null);
      setRun(updatedRun);
      if (action === "look_again") location.hash = `#/runs/${run.id}/steps`;
      else toast.success(t("Your decision is saved"));
    });

  if (run.status !== "waiting") return <SavedDecision run={run} agreeText={agreeText} />;
  return (
    <section data-testid="decision" className="no-print rounded-2xl border bg-card p-5 @2xl:sticky @2xl:top-20">
      <h2 className="text-xl font-normal tracking-[-0.025em]">{t("You decide")}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{t("The agent only gives advice. It never sends anything.")}</p>
      <div className="mt-5 grid grid-cols-1 gap-2">
        <Button
          size="lg"
          className="h-auto min-h-11 py-2.5 leading-snug whitespace-normal"
          disabled={busy}
          onClick={() => send("approve")}
        >
          {busy && !dialog && <Spinner data-icon="inline-start" />}
          {agreeText}
        </Button>
        <Button size="lg" variant="outline" disabled={busy} onClick={() => setDialog("reject")}>
          {t("Disagree")}
        </Button>
        <Button size="lg" variant="ghost" className="px-2" disabled={busy} onClick={() => setDialog("look_again")}>
          {t("Ask the agent to look again")}
        </Button>
      </div>
      {!dialog && error && (
        <div className="mt-3">
          <ErrorMessage text={error} />
        </div>
      )}
      {dialog && (
        <NoteDialog
          key={dialog}
          action={dialog}
          usesBuiltInRules={run.mode === "offline"}
          busy={busy}
          error={error}
          close={() => setDialog(null)}
          send={(note) => send(dialog, note)}
        />
      )}
    </section>
  );
}

function SavedDecision({ run, agreeText }: { run: Run; agreeText: string }) {
  const lastDecision = run.decisions.at(-1);
  if (!lastDecision || lastDecision.action === "look_again") return null;
  return (
    <section data-testid="decision" className="rounded-2xl border bg-card p-5 @2xl:sticky @2xl:top-20" role="status">
      <p className="text-sm text-muted-foreground">{t("Your decision")}</p>
      <h2 className="mt-1 text-xl leading-snug font-normal tracking-[-0.025em]">
        {lastDecision.action === "approve" ? agreeText : t("You disagreed")}
      </h2>
      {lastDecision.note && (
        <p className="mt-2 text-sm">
          <bdi>{lastDecision.note}</bdi>
        </p>
      )}
      <p className="mt-2 text-xs text-muted-foreground">{time(lastDecision.at)}</p>
    </section>
  );
}

type NoteDialogProps = {
  action: ActionWithNote;
  usesBuiltInRules: boolean;
  busy: boolean;
  error: string;
  close: () => void;
  send: (note: string) => void;
};

/** Disagreeing and asking again both need a few words from you. */
function NoteDialog({ action, usesBuiltInRules, busy, error, close, send }: NoteDialogProps) {
  const [note, setNote] = useState("");
  const isQuestion = action === "look_again";
  return (
    <Dialog open onOpenChange={(isOpen) => !isOpen && close()}>
      <DialogContent className="sm:max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            send(note);
          }}
        >
          <DialogHeader>
            <DialogTitle>{isQuestion ? t("Ask the agent to look again") : t("Disagree")}</DialogTitle>
            <DialogDescription>
              {isQuestion
                ? t("The agent runs its analysis again and gives a new recommendation. For a question, use the chat.")
                : t("Your reason is saved with this evaluation.")}
            </DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor="note">
              {isQuestion ? t("What should it look at?") : t("Why do you disagree?")}
            </FieldLabel>
            <Textarea
              id="note"
              rows={4}
              maxLength={1000}
              required
              autoFocus
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder={isQuestion ? t("For example: how can a bidder use a partner?") : ""}
            />
            {isQuestion && usesBuiltInRules && (
              <FieldDescription>
                {t(
                  "The built-in rules can't answer in words. They search the rulebook with your question and compare the costs again.",
                )}
              </FieldDescription>
            )}
          </Field>
          <ErrorMessage text={error} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={close}>
              {t("Cancel")}
            </Button>
            <Button type="submit" disabled={busy || !note.trim()}>
              {busy && <Spinner data-icon="inline-start" />}
              {t("Send")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
