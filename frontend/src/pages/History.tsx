/** Every evaluation in one table. Open one to see its result, or how the agent got there. */
import { ChevronRight, Ellipsis, RotateCw, Trash2, Workflow } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { DecisionLabel, StatusBadge } from "@/components/shared/badges";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { PageHeader } from "@/components/shared/page";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { analyse, api, useAction, useData, type Settings, type ShortRun } from "@/lib/api";
import { both, t, time, tx } from "@/lib/i18n";

type Evaluation = ShortRun & { title: string; agency: string; logo?: string };
type Filter = "all" | "waiting" | "decided";

const isDecided = (evaluation: Evaluation) => evaluation.status === "approved" || evaluation.status === "rejected";

export default function HistoryPage({ settings }: { settings: Settings | null }) {
  const { data: evaluations, error, reload } = useData<Evaluation[]>("/runs");
  const [filter, setFilter] = useState<Filter>("all");
  const [isAsking, setIsAsking] = useState(false);
  if (!evaluations) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const inFilter: Record<Filter, Evaluation[]> = {
    all: evaluations,
    waiting: evaluations.filter((evaluation) => evaluation.status === "waiting"),
    decided: evaluations.filter(isDecided),
  };
  const filterNames: Record<Filter, string> = { all: t("All"), waiting: t("Waiting for you"), decided: t("Decided") };

  return (
    <div className="grid gap-6">
      <PageHeader
        title={t("Evaluations")}
        description={t("Every analysis is saved. Open the result, or see step by step how the agent got there.")}
        actions={
          evaluations.length > 0 && (
            <Button variant="outline" onClick={() => setIsAsking(true)}>
              <Trash2 data-icon="inline-start" aria-hidden /> {t("Start fresh")}
            </Button>
          )
        }
      />
      {evaluations.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyTitle>{t("Nothing here yet")}</EmptyTitle>
            <EmptyDescription>{t("Choose a tender and start the agent. It will appear here.")}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button asChild>
              <a href="#/">{t("Go to the tenders")}</a>
            </Button>
          </EmptyContent>
        </Empty>
      ) : (
        <div>
          <Tabs value={filter} onValueChange={(value) => setFilter(value as Filter)} className="mb-3">
            <TabsList>
              {(Object.keys(filterNames) as Filter[]).map((name) => (
                <TabsTrigger key={name} value={name}>
                  {filterNames[name]}{" "}
                  <span className="text-xs text-muted-foreground tabular-nums">{inFilter[name].length}</span>
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          {inFilter[filter].length ? (
            <EvaluationsTable evaluations={inFilter[filter]} settings={settings} />
          ) : (
            <Empty className="border">
              <EmptyHeader>
                <EmptyTitle>{t("Nothing here yet")}</EmptyTitle>
              </EmptyHeader>
            </Empty>
          )}
        </div>
      )}
      <StartFreshDialog isOpen={isAsking} setIsOpen={setIsAsking} onDone={reload} />
    </div>
  );
}

function EvaluationsTable({ evaluations, settings }: { evaluations: Evaluation[]; settings: Settings | null }) {
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableHeader>
          <TableRow className="bg-muted/40 hover:bg-muted/40">
            <TableHead className="ps-4">{t("Tender")}</TableHead>
            <TableHead className="hidden sm:table-cell">{t("Advice")}</TableHead>
            <TableHead className="hidden md:table-cell">{t("Status")}</TableHead>
            <TableHead className="hidden lg:table-cell">{t("Started")}</TableHead>
            <TableHead className="hidden text-end lg:table-cell">{t("Time")}</TableHead>
            <TableHead className="w-20">
              <span className="sr-only">{t("Open")}</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {evaluations.map((evaluation) => (
            <EvaluationRow key={evaluation.id} evaluation={evaluation} settings={settings} />
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function EvaluationRow({ evaluation, settings }: { evaluation: Evaluation; settings: Settings | null }) {
  const { run } = useAction((message) => toast.error(tx(message)));
  return (
    <TableRow className="group relative">
      <TableCell className="py-3 ps-4 whitespace-normal">
        <div className="flex items-center gap-3">
          <OrganizationLogo of={evaluation} />
          <div className="min-w-0">
            <a
              href={`#/runs/${evaluation.id}/${evaluation.decision ? "result" : "steps"}`}
              className="font-medium outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-inset"
            >
              {both(evaluation, "title")}
            </a>
            <p className="text-[0.8125rem] text-muted-foreground">
              {both(evaluation, "agency")} · {t("Analysis {n}", { n: evaluation.number })}
            </p>
            {evaluation.decision && (
              <DecisionLabel decision={evaluation.decision} className="mt-1 text-[0.8125rem] sm:hidden" />
            )}
          </div>
        </div>
      </TableCell>
      <TableCell className="hidden sm:table-cell">
        {evaluation.decision ? (
          <DecisionLabel decision={evaluation.decision} />
        ) : (
          <span className="text-muted-foreground">{t("No result")}</span>
        )}
      </TableCell>
      <TableCell className="hidden md:table-cell">
        <StatusBadge status={evaluation.status} />
      </TableCell>
      <TableCell className="hidden text-muted-foreground tabular-nums lg:table-cell">
        {time(evaluation.created_at)}
      </TableCell>
      <TableCell className="hidden text-end text-muted-foreground tabular-nums lg:table-cell">
        {t("{n} s", { n: evaluation.seconds })}
      </TableCell>
      <TableCell className="pe-3">
        <div className="flex items-center justify-end gap-1">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" className="relative z-10" aria-label={t("More")}>
                <Ellipsis aria-hidden />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-auto min-w-48">
              <DropdownMenuItem asChild>
                <a href={`#/runs/${evaluation.id}/steps`}>
                  <Workflow aria-hidden /> {t("See the execution")}
                </a>
              </DropdownMenuItem>
              <DropdownMenuItem
                disabled={!settings}
                onSelect={() => run(() => analyse(evaluation.tender_id, settings?.live_ready ? "live" : "offline"))}
              >
                <RotateCw aria-hidden /> {t("Analyse again")}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <ChevronRight className="size-4 text-muted-foreground/60 rtl:rotate-180" aria-hidden />
        </div>
      </TableCell>
    </TableRow>
  );
}

type DialogProps = { isOpen: boolean; setIsOpen: (isOpen: boolean) => void; onDone: () => void };

function StartFreshDialog({ isOpen, setIsOpen, onDone }: DialogProps) {
  const { busy, error, run } = useAction();
  const deleteEverything = () =>
    run(async () => {
      await api("/reset", "POST");
      setIsOpen(false);
      onDone();
    });
  return (
    <AlertDialog open={isOpen} onOpenChange={setIsOpen}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t("Start fresh?")}</AlertDialogTitle>
          <AlertDialogDescription>
            {t("This deletes all analyses and your own files, and puts the company back as it was.")}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <ErrorMessage text={error} />
        <AlertDialogFooter>
          <AlertDialogCancel>{t("Cancel")}</AlertDialogCancel>
          <Button variant="destructive" disabled={busy} onClick={deleteEverything}>
            {t("Delete everything")}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
