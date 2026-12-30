/** Chat with the agent about this tender. Each question takes its own path: the agent uses only the tools
 *  that the question needs, and you see every step while it works. A chat never changes the recommendation.
 *
 *  On a wide screen the chat is a panel beside the page, so you can read the result and ask at the same time.
 *  On a smaller screen it opens on top of the page, and on a phone it fills the screen. */
import {
  ArrowUp,
  Calculator,
  Check,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  Copy,
  ExternalLink,
  Lightbulb,
  Mail,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type RefObject } from "react";
import { createPortal } from "react-dom";
import { StepInspector } from "@/components/evaluation/step-inspector";
import { ErrorMessage } from "@/components/shared/feedback";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useSidebar } from "@/components/ui/sidebar";
import { Spinner } from "@/components/ui/spinner";
import { useIsMobile } from "@/hooks/use-mobile";
import { useChat, type ChatQuestion, type Run, type Settings, type Tender } from "@/lib/api";
import { buildAgentSteps, type AgentStep } from "@/lib/execution";
import { both, getLang, num, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const WIDTH_FOR_PANEL = 1280; // narrower windows have no room for a panel beside the page
const WIDTH_FOR_PANEL_AND_MENU = 1600; // below this, the menu becomes small while the panel is open
const STEPS_SHOWN_AFTER_ANSWER = 3; // a longer list closes when the answer is there
const SAVED_CHOICE = "chat-panel";

type ChatProps = { run: Run; tender: Tender; settings: Settings | null };

export function Chat({ run, tender, settings }: ChatProps) {
  const isNarrow = useIsMobile(WIDTH_FOR_PANEL);
  const [isOpen, setIsOpen] = useState(
    () => innerWidth >= WIDTH_FOR_PANEL && localStorage.getItem(SAVED_CHOICE) !== "closed",
  );
  const [draft, setDraft] = useState(""); // lives here, so closing the chat does not lose your words
  const [wantsFocus, setWantsFocus] = useState(false);
  const chat = useChat(run.id);
  const isPanel = isOpen && !isNarrow;
  usePlaceForPanel(isPanel);

  function change(next: boolean) {
    setIsOpen(next);
    setWantsFocus(next && !isNarrow); // on a phone, the keyboard would cover the chat
    if (!isNarrow) localStorage.setItem(SAVED_CHOICE, next ? "open" : "closed");
  }

  const content = (
    <ChatContent {...{ run, tender, settings, chat, draft, setDraft, wantsFocus }} close={() => change(false)} />
  );
  return (
    <>
      {!isOpen && <Launcher isWorking={chat.isWorking} open={() => change(true)} />}
      {isPanel &&
        createPortal(
          <motion.aside
            data-testid="chat"
            aria-label={t("Chat with the agent")}
            initial={{ opacity: 0, x: getLang() === "ar" ? -24 : 24 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="no-print fixed inset-y-3 end-3 z-30 flex w-(--chat-width) flex-col overflow-hidden rounded-2xl border bg-card shadow-[0_1px_2px_rgb(0_0_0/0.04),0_12px_32px_-12px_rgb(0_0_0/0.14)]"
          >
            {content}
          </motion.aside>,
          document.body,
        )}
      <Sheet open={isOpen && isNarrow} onOpenChange={change}>
        <SheetContent
          data-testid="chat"
          side={getLang() === "ar" ? "left" : "right"}
          showCloseButton={false}
          className="h-dvh gap-0 bg-card data-[side=left]:h-dvh data-[side=left]:w-full data-[side=left]:sm:max-w-md data-[side=right]:h-dvh data-[side=right]:w-full data-[side=right]:sm:max-w-md"
        >
          <SheetTitle className="sr-only">{t("Chat with the agent")}</SheetTitle>
          <SheetDescription className="sr-only">{both(tender, "title")}</SheetDescription>
          {content}
        </SheetContent>
      </Sheet>
    </>
  );
}

/** Move the page aside while the panel is open (see index.css), and make the menu small if there is little room. */
function usePlaceForPanel(isPanel: boolean) {
  const { open: menuIsOpen, setOpen: setMenuOpen } = useSidebar();
  const menu = useRef({ menuIsOpen, setMenuOpen });
  menu.current = { menuIsOpen, setMenuOpen };
  useEffect(() => {
    if (!isPanel) return;
    document.documentElement.dataset.chat = "open";
    const makesMenuSmall = innerWidth < WIDTH_FOR_PANEL_AND_MENU && menu.current.menuIsOpen;
    if (makesMenuSmall) menu.current.setMenuOpen(false);
    return () => {
      delete document.documentElement.dataset.chat;
      if (makesMenuSmall) menu.current.setMenuOpen(true);
    };
  }, [isPanel]);
}

/** The round button in the corner while the chat is closed. */
const Launcher = ({ isWorking, open }: { isWorking: boolean; open: () => void }) =>
  createPortal(
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, ease: "easeOut" }}
      className="no-print fixed end-4 bottom-[max(1rem,env(safe-area-inset-bottom))] z-30 sm:end-6 sm:bottom-6"
    >
      <Button
        className="h-12 gap-2.5 rounded-full px-5 text-[0.9375rem] shadow-[0_8px_24px_-6px_rgb(0_0_0/0.35)]"
        onClick={open}
      >
        {isWorking ? <Spinner /> : <Sparkles aria-hidden />}
        {t("Ask the agent")}
      </Button>
    </motion.div>,
    document.body,
  );

type ChatContentProps = ChatProps & {
  chat: ReturnType<typeof useChat>;
  draft: string;
  setDraft: (text: string) => void;
  wantsFocus: boolean;
  close: () => void;
};

function ChatContent({ run, tender, settings, chat, draft, setDraft, wantsFocus, close }: ChatContentProps) {
  const { questions, isLoaded, error, busy, isWorking, ask } = chat;
  const input = useRef<HTMLTextAreaElement>(null);
  const last = questions.at(-1);
  const blockedBecause =
    settings?.live_ready === false
      ? t("The chat needs an AI model. Add OPENAI_API_KEY to the .env file.")
      : run.status === "stopped"
        ? t("You can chat when the agent has finished its analysis.")
        : "";
  const canAsk = !blockedBecause && !isWorking && !busy;
  const messages = useStayAtEnd(`${questions.length} ${last?.steps.length} ${last?.status}`);

  useEffect(() => {
    if (wantsFocus) input.current?.focus({ preventScroll: true });
  }, [wantsFocus]);

  async function send(question: string) {
    if (!question.trim() || !canAsk) return;
    if (await ask(question)) setDraft("");
  }

  return (
    <>
      <header className="flex items-center gap-3 border-b px-4 py-3">
        <AgentMark className="size-9 rounded-xl" />
        <div className="min-w-0 flex-1">
          <h2 className="text-sm leading-5 font-semibold tracking-[-0.01em]">{t("Ask the agent")}</h2>
          <p className="truncate text-xs text-muted-foreground" role="status">
            {isWorking ? t("Working on your question…") : both(tender, "title")}
          </p>
        </div>
        <Button variant="ghost" size="icon" aria-label={t("Close the chat")} onClick={close}>
          <X aria-hidden />
        </Button>
      </header>

      <div ref={messages} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5">
        {isLoaded && questions.length === 0 && <Welcome isBlocked={Boolean(blockedBecause)} send={send} />}
        <ol className="grid grid-cols-1 gap-7" aria-live="polite">
          {questions.map((question) => (
            <li key={question.id} className="min-w-0">
              <Exchange
                question={question}
                runId={run.id}
                retry={question === last && canAsk ? () => ask(question.question) : undefined}
              />
            </li>
          ))}
        </ol>
      </div>

      <footer className="border-t bg-card px-3 pt-3 pb-[max(0.625rem,env(safe-area-inset-bottom))]">
        {error && (
          <div className="mb-3">
            <ErrorMessage text={error} />
          </div>
        )}
        <Composer {...{ input, draft, setDraft, send, canAsk }} isBlocked={Boolean(blockedBecause)} />
        <p className="mt-2 px-1 text-center text-[0.6875rem] leading-4 text-balance text-muted-foreground">
          {blockedBecause || t("The recommendation stays the same. Check important answers.")}
        </p>
      </footer>
    </>
  );
}

const AgentMark = ({ className }: { className?: string }) => (
  <span className={cn("grid shrink-0 place-items-center bg-brand/12 text-brand", className)}>
    <Sparkles className="size-[45%]" aria-hidden />
  </span>
);

/** Keep the newest message in sight. If you scrolled up to read, a new step does not pull you down. */
function useStayAtEnd(newest: string) {
  const box = useRef<HTMLDivElement>(null);
  const isAtEnd = useRef(true);
  const messageCount = newest.split(" ")[0];
  useEffect(() => {
    const element = box.current!;
    const onScroll = () => {
      isAtEnd.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
    };
    element.addEventListener("scroll", onScroll, { passive: true });
    return () => element.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => {
    isAtEnd.current = true; // your own new question is always in sight
  }, [messageCount]);
  useEffect(() => {
    if (isAtEnd.current) box.current!.scrollTop = box.current!.scrollHeight;
  }, [newest]);
  return box;
}

/** What you see before the first question. */
function Welcome({ isBlocked, send }: { isBlocked: boolean; send: (question: string) => void }) {
  const suggestions = [
    { Icon: Lightbulb, text: t("Explain the advice in simple words") },
    { Icon: Calculator, text: t("What if the price is 10% higher?") },
    { Icon: ShieldAlert, text: t("What is the biggest risk?") },
    { Icon: Mail, text: t("Write an email with our questions to the agency") },
  ];
  return (
    <div className="flex min-h-full flex-col justify-center">
      <AgentMark className="size-12 rounded-2xl" />
      <h3 className="mt-4 text-lg font-semibold tracking-[-0.02em]">{t("What do you want to know?")}</h3>
      <p className="mt-1 text-sm text-pretty text-muted-foreground">
        {t("The agent knows this tender and its analysis. It uses only the tools that your question needs.")}
      </p>
      {!isBlocked && (
        <ul className="mt-5 grid gap-2">
          {suggestions.map(({ Icon, text }) => (
            <li key={text}>
              <button
                onClick={() => send(text)}
                className="flex w-full items-center gap-3 rounded-xl border px-3.5 py-3 text-start text-sm transition-colors outline-none hover:border-brand/40 hover:bg-brand/5 focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Icon className="size-4 shrink-0 text-brand" aria-hidden />
                {text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

type ComposerProps = {
  input: RefObject<HTMLTextAreaElement | null>;
  draft: string;
  setDraft: (text: string) => void;
  send: (question: string) => void;
  canAsk: boolean;
  isBlocked: boolean;
};

function Composer({ input, draft, setDraft, send, canAsk, isBlocked }: ComposerProps) {
  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }
  /** Enter sends, and Shift + Enter starts a new line. */
  function sendOnEnter(event: KeyboardEvent) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    send(draft);
  }
  return (
    <form
      onSubmit={submit}
      className="flex items-end gap-2 rounded-2xl border border-input bg-background p-1.5 ps-3.5 shadow-xs transition-[border-color,box-shadow] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/25"
    >
      <textarea
        ref={input}
        id="chat-question"
        dir={draft ? "auto" : undefined} // the placeholder follows the page
        rows={1}
        maxLength={2000}
        className="field-sizing-content max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent py-2 text-base leading-5 outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed md:text-sm md:leading-5"
        aria-label={t("Your question")}
        placeholder={t("Ask about this tender…")}
        disabled={isBlocked}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={sendOnEnter}
      />
      <Button
        type="submit"
        size="icon-lg"
        className="rounded-xl"
        aria-label={t("Send")}
        disabled={!canAsk || !draft.trim()}
      >
        <ArrowUp aria-hidden />
      </Button>
    </form>
  );
}

type ExchangeProps = { question: ChatQuestion; runId: string; retry?: () => void };

/** One question, the steps that the agent took for it, and its answer. */
function Exchange({ question, runId, retry }: ExchangeProps) {
  const isWorking = question.status === "working";
  const steps = buildAgentSteps(question.steps, isWorking);
  const toolSteps = steps.filter((step) => step.tool);
  const isThinking = isWorking && !toolSteps.some((step) => step.state === "working");
  return (
    <article className="grid grid-cols-1 gap-3.5">
      <div className="ms-auto max-w-[88%] rounded-2xl rounded-ee-md bg-brand/12 px-3.5 py-2.5 text-sm">
        <p dir="auto" className="break-words whitespace-pre-wrap">
          {question.question}
        </p>
      </div>
      {toolSteps.length > 0 && <ToolSteps steps={toolSteps} isWorking={isWorking} runId={runId} />}
      {isThinking && (
        <p className="flex items-center gap-2.5 text-[0.8125rem] text-muted-foreground">
          <Spinner className="size-3.5 text-brand" />
          {toolSteps.length ? t("Thinking about the next step…") : t("Reading your question…")}
        </p>
      )}
      {question.status === "answered" && (
        <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}>
          <AnswerText text={question.answer} />
          <AnswerFacts question={question} usedNoTool={toolSteps.length === 0} />
        </motion.div>
      )}
      {question.status === "failed" && (
        <ErrorMessage
          text={question.error}
          action={
            retry && (
              <Button size="sm" onClick={retry}>
                {t("Continue")}
              </Button>
            )
          }
        />
      )}
    </article>
  );
}

/** The answer is plain text. Lines that start with "- " become a list. */
function AnswerText({ text }: { text: string }) {
  return (
    <div data-testid="chat-answer" className="grid grid-cols-1 gap-2 text-sm leading-relaxed">
      {text
        .split("\n")
        .filter((line) => line.trim())
        .map((line, i) =>
          line.startsWith("- ") ? (
            <p
              key={i}
              dir="auto"
              className="relative ps-4 break-words before:absolute before:start-0 before:text-brand before:content-['•']"
            >
              {line.slice(2)}
            </p>
          ) : (
            <p key={i} dir="auto" className="break-words">
              {line}
            </p>
          ),
        )}
    </div>
  );
}

function AnswerFacts({ question, usedNoTool }: { question: ChatQuestion; usedNoTool: boolean }) {
  const [isCopied, setIsCopied] = useState(false);
  const tokens = (question.usage.input ?? 0) + (question.usage.output ?? 0);
  const facts = [t("{n} s", { n: question.seconds })];
  if (usedNoTool) facts.unshift(t("No tool needed"));
  if (tokens > 0) facts.push(t("{n} tokens", { n: num(tokens) }));
  const copy = async () => {
    await navigator.clipboard.writeText(question.answer);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 1500);
  };
  return (
    <div className="-ms-2 mt-1.5 flex flex-wrap items-center text-muted-foreground">
      <Button variant="ghost" size="xs" className="font-normal" onClick={copy}>
        {isCopied ? <Check aria-hidden /> : <Copy aria-hidden />} {isCopied ? t("Copied") : t("Copy")}
      </Button>
      {question.trace && (
        <Button variant="ghost" size="xs" className="font-normal" asChild>
          <a href={question.trace} target="_blank" rel="noreferrer">
            <ExternalLink aria-hidden /> {t("Trace")}
          </a>
        </Button>
      )}
      <span className="ms-auto ps-2 text-[0.6875rem] tabular-nums">{facts.join(" · ")}</span>
    </div>
  );
}

/** Everything that the agent did for one question. Open a step to see why, what went in and what came out. */
function ToolSteps({ steps, isWorking, runId }: { steps: AgentStep[]; isWorking: boolean; runId: string }) {
  const [choice, setChoice] = useState<boolean | null>(null); // null: you did not open or close it yourself
  const isOpen = choice ?? (isWorking || steps.length <= STEPS_SHOWN_AFTER_ANSWER);
  return (
    <Collapsible open={isOpen} onOpenChange={setChoice} data-testid="chat-steps" className="rounded-xl border">
      <CollapsibleTrigger className="group flex w-full items-center gap-2 rounded-xl px-3 py-2 text-start text-xs text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <span className="flex-1">{isWorking ? t("How the agent works") : t("How the agent found this")}</span>
        <span className="tabular-nums">{t("Tools: {n}", { n: steps.length })}</span>
        <ChevronDown className="size-3.5 transition-transform group-data-[state=open]:rotate-180" aria-hidden />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ol className="divide-y border-t">
          {steps.map((step) => (
            <li key={step.id}>
              <ToolStep step={step} runId={runId} />
            </li>
          ))}
        </ol>
      </CollapsibleContent>
    </Collapsible>
  );
}

function ToolStep({ step, runId }: { step: AgentStep; runId: string }) {
  const iconClass = "mt-[3px] size-3.5 shrink-0";
  return (
    <Collapsible>
      <CollapsibleTrigger className="group flex w-full items-start gap-2.5 px-3 py-2.5 text-start text-[0.8125rem] leading-5 outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset">
        {step.state === "working" ? (
          <Spinner className={cn(iconClass, "text-brand")} />
        ) : step.state === "problem" ? (
          <CircleAlert className={cn(iconClass, "text-warning")} aria-hidden />
        ) : (
          <CircleCheck className={cn(iconClass, "text-success")} aria-hidden />
        )}
        <span className="min-w-0 flex-1">
          <span className="font-medium">{step.title}</span>
          <span className="block text-xs text-muted-foreground">
            <bdi>{step.finding || step.reason}</bdi>
          </span>
        </span>
        <ChevronDown
          className="mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform group-data-[state=open]:rotate-180"
          aria-hidden
        />
      </CollapsibleTrigger>
      <CollapsibleContent className="border-t bg-muted/30">
        <StepInspector step={step} runId={runId} isNarrow />
      </CollapsibleContent>
    </Collapsible>
  );
}
