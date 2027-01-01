/** One evaluation, in three views:
 *    result       the recommendation, and your decision
 *    walkthrough  the business facts behind it, one slide at a time
 *    steps        how the agent worked: the workflow, the replay, and the input and output of each step */
import { Download, Ellipsis, ExternalLink, FileText, Printer } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Chat } from "@/components/evaluation/chat";
import { DocumentSheet, type DocumentPlace } from "@/components/document/document-sheet";
import { Recommendation } from "@/components/evaluation/recommendation";
import { Walkthrough } from "@/components/evaluation/walkthrough";
import { StatusBadge } from "@/components/shared/badges";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { PageHeader } from "@/components/shared/page";
import { StartAgentButton } from "@/components/shared/start-agent-button";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, useAction, useData, useRun, type Run, type Settings, type Tender } from "@/lib/api";
import { both, t, time } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const Execution = lazy(() => import("@/components/evaluation/execution"));

type Props = { id: string; tab: string; settings: Settings | null };

export default function EvaluationPage({ id, tab, settings }: Props) {
  const { run, steps, loaded, error, setRun } = useRun(id);
  if (!run) return error ? <ErrorMessage text={error} /> : <LoadingPage />;
  return <LoadedEvaluation {...{ run, steps, loaded, setRun, tab, settings }} />;
}

type LoadedProps = Pick<ReturnType<typeof useRun>, "steps" | "loaded" | "setRun"> & {
  run: Run;
  tab: string;
  settings: Settings | null;
};

function LoadedEvaluation({ run, steps, loaded, setRun, tab, settings }: LoadedProps) {
  const { data: tender, error } = useData<Tender>(`/tenders/${run.tender_id}`);
  const { busy, error: continueError, run: act } = useAction();
  const [documentPlace, setDocumentPlace] = useState<DocumentPlace | null>(null);
  if (!tender) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const isRunning = run.status === "running";
  const hasResult = Boolean(run.result) && !isRunning;
  const view = hasResult && tab !== "steps" ? (tab === "walkthrough" ? "walkthrough" : "result") : "steps";
  const continueRun = () => act(async () => setRun(await api(`/runs/${run.id}/continue`, "POST")));

  return (
    <div className={cn("flex flex-1 flex-col gap-6", hasResult && "pb-14") /* room for the chat button */}>
      <PageHeader
        title={both(tender, "title")}
        logoOf={tender}
        description={
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <StatusBadge status={run.status} />
            {both(tender, "agency")} · {t("Analysis {n}", { n: run.number })} · {time(run.created_at)}
          </span>
        }
        actions={
          <>
            <Button variant="outline" onClick={() => setDocumentPlace({})}>
              <FileText data-icon="inline-start" aria-hidden /> {t("Document")}
            </Button>
            {!isRunning && <StartAgentButton tenderId={run.tender_id} settings={settings} again />}
            <MoreMenu run={run} canPrint={view === "result"} />
          </>
        }
      />
      {run.status === "stopped" && (
        <ErrorMessage
          text={run.error}
          action={
            <Button size="sm" disabled={busy} onClick={continueRun}>
              {t("Continue")}
            </Button>
          }
        />
      )}
      <ErrorMessage text={continueError} />
      {hasResult && (
        <Tabs value={view} onValueChange={(name) => (location.hash = `#/runs/${run.id}/${name}`)} className="no-print">
          <TabsList variant="line" className="w-full justify-start gap-6 px-0 border-b" aria-label={t("This analysis")}>
            <TabsTrigger value="result" className="flex-none px-0">
              {t("Recommendation")}
            </TabsTrigger>
            <TabsTrigger value="walkthrough" className="flex-none px-0">
              {t("Walkthrough")}
            </TabsTrigger>
            <TabsTrigger value="steps" className="flex-none px-0">
              {t("Execution")}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      )}
      {view === "result" && loaded && (
        <Recommendation run={run} tender={tender} steps={steps} setRun={setRun} openDocument={setDocumentPlace} />
      )}
      {view === "walkthrough" && loaded && <Walkthrough run={run} tender={tender} events={steps} />}
      {view === "steps" && (
        <Suspense fallback={<Skeleton className="min-h-96 flex-1 rounded-xl" />}>
          <Execution run={run} events={steps} />
        </Suspense>
      )}
      {hasResult && <Chat run={run} tender={tender} settings={settings} />}
      <DocumentSheet tender={tender} place={documentPlace} close={() => setDocumentPlace(null)} />
    </div>
  );
}

const MoreMenu = ({ run, canPrint }: { run: Run; canPrint: boolean }) => (
  <DropdownMenu>
    <DropdownMenuTrigger asChild>
      <Button variant="outline" size="icon" aria-label={t("More")}>
        <Ellipsis aria-hidden />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" className="w-auto min-w-52">
      {run.trace && (
        <DropdownMenuItem asChild>
          <a href={run.trace} target="_blank" rel="noreferrer">
            <ExternalLink aria-hidden /> {t("View Full AI Trace")}
          </a>
        </DropdownMenuItem>
      )}
      <DropdownMenuItem asChild>
        <a href={`/api/runs/${run.id}/download`} download>
          <Download aria-hidden /> {t("Download everything")}
        </a>
      </DropdownMenuItem>
      {canPrint && (
        <DropdownMenuItem onSelect={() => setTimeout(print)}>
          <Printer aria-hidden /> {t("Print or save as PDF")}
        </DropdownMenuItem>
      )}
    </DropdownMenuContent>
  </DropdownMenu>
);
