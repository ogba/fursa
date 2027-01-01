/** Page 1: every tender in one table. Choose one, or add your own file. */
import { ChevronRight, Plus, Search } from "lucide-react";
import { useState, type ReactNode } from "react";
import { AddTenderDialog } from "@/components/document/add-tender-dialog";
import { DecisionLabel, StatusBadge } from "@/components/shared/badges";
import { DaysLeft } from "@/components/shared/deadline";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { PageHeader } from "@/components/shared/page";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useData, type Settings, type Tender } from "@/lib/api";
import { both, day, daysUntil, sar, t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type Filter = "all" | "real" | "practice" | "own";

const kindOf = (tender: Tender): Filter => (tender.own_file ? "own" : tender.practice ? "practice" : "real");

export default function TendersPage(_: { settings: Settings | null }) {
  const { data: tenders, error } = useData<Tender[]>("/tenders");
  const [filter, setFilter] = useState<Filter>("all");
  const [searchText, setSearchText] = useState("");
  const [isAdding, setIsAdding] = useState(false);

  if (!tenders) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const count = (kind: Filter) => tenders.filter((tender) => kind === "all" || kindOf(tender) === kind).length;
  const filters: [Filter, string][] = [
    ["all", t("All")],
    ["real", t("Real")],
    ["practice", t("Practice")],
    ["own", t("Your files")],
  ];
  const visibleTenders = tenders.filter((tender) => {
    const words = `${tender.title} ${tender.title_ar} ${tender.agency} ${tender.agency_ar} ${tender.reference ?? ""}`;
    const isInFilter = filter === "all" || kindOf(tender) === filter;
    return isInFilter && words.toLowerCase().includes(searchText.trim().toLowerCase());
  });

  return (
    <div className="grid gap-8">
      <PageHeader
        title={t("Tenders")}
        description={t("Choose a tender. The agent checks it against our company and tells you if we should bid.")}
        actions={
          <Button onClick={() => setIsAdding(true)}>
            <Plus data-icon="inline-start" aria-hidden /> {t("Add a tender")}
          </Button>
        }
      />
      <Overview tenders={tenders} />
      <div>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Tabs value={filter} onValueChange={(value) => setFilter(value as Filter)}>
            <TabsList>
              {filters
                .filter(([kind]) => kind === "all" || count(kind) > 0)
                .map(([kind, name]) => (
                  <TabsTrigger key={kind} value={kind}>
                    {name} <span className="text-xs text-muted-foreground tabular-nums">{count(kind)}</span>
                  </TabsTrigger>
                ))}
            </TabsList>
          </Tabs>
          <InputGroup className="ms-auto w-full sm:w-64">
            <InputGroupAddon>
              <Search aria-hidden />
            </InputGroupAddon>
            <InputGroupInput
              type="search"
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder={t("Filter by name")}
              aria-label={t("Filter by name")}
            />
          </InputGroup>
        </div>
        {visibleTenders.length ? (
          <TendersTable tenders={visibleTenders} />
        ) : (
          <Empty className="border">
            <EmptyHeader>
              <EmptyTitle>{t("Nothing found")}</EmptyTitle>
              <EmptyDescription>{t("Try another word, or add your own tender.")}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </div>
      <AddTenderDialog isOpen={isAdding} setIsOpen={setIsAdding} />
    </div>
  );
}

/** Four numbers about all tenders. */
function Overview({ tenders }: { tenders: Tender[] }) {
  const openTenders = tenders.filter((tender) => !tender.closing || daysUntil(tender.closing) >= 0);
  const totalValue = openTenders.reduce((sum, tender) => sum + (tender.value ?? 0), 0);
  const waiting = tenders.filter((tender) => tender.runs[0]?.status === "waiting").length;
  const nextToClose = openTenders
    .filter((tender) => tender.closing)
    .sort((a, b) => a.closing!.localeCompare(b.closing!))[0];
  return (
    <dl className="grid grid-cols-2 gap-2.5 md:gap-3 xl:grid-cols-4">
      <BigNumber name={t("Waiting for your decision")} isImportant={waiting > 0}>
        {waiting}
      </BigNumber>
      <BigNumber name={t("Open tenders")}>{openTenders.length}</BigNumber>
      <BigNumber name={t("Total value")}>{sar(totalValue)}</BigNumber>
      {nextToClose && <BigNumber name={t("Next to close")}>{day(nextToClose.closing!)}</BigNumber>}
    </dl>
  );
}

/** The important one is a green block, because it needs something from you. */
const BigNumber = ({ name, isImportant, children }: { name: string; isImportant?: boolean; children: ReactNode }) => (
  <div
    className={cn(
      "flex min-h-28 flex-col justify-between gap-4 rounded-xl p-4 md:min-h-32 md:p-5",
      isImportant ? "bg-go text-ink" : "border bg-card",
    )}
  >
    <dt className={cn("text-sm", !isImportant && "text-muted-foreground")}>{name}</dt>
    <dd className="text-xl leading-none font-light tracking-[-0.03em] whitespace-nowrap tabular-nums sm:text-3xl">
      {children}
    </dd>
  </div>
);

function TendersTable({ tenders }: { tenders: Tender[] }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="ps-4">{t("Tender")}</TableHead>
            <TableHead className="hidden text-end md:table-cell">{t("Value")}</TableHead>
            <TableHead className="hidden ps-8 md:table-cell">{t("Closes")}</TableHead>
            <TableHead className="hidden sm:table-cell">{t("Last advice")}</TableHead>
            <TableHead className="hidden lg:table-cell">{t("Status")}</TableHead>
            <TableHead className="w-10">
              <span className="sr-only">{t("Open")}</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tenders.map((tender) => (
            <TenderRow key={tender.id} tender={tender} />
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function TenderRow({ tender }: { tender: Tender }) {
  const lastResult = tender.runs.find((run) => run.decision);
  const lastRun = tender.runs[0];
  return (
    <TableRow className="group relative">
      <TableCell className="py-3 ps-4 whitespace-normal">
        <div className="flex items-center gap-3">
          <OrganizationLogo of={tender} />
          <div className="min-w-0">
            {/* the link covers the whole row */}
            <a
              href={`#/tenders/${tender.id}`}
              className="font-medium outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-inset"
            >
              {both(tender, "title")}
            </a>
            <p className="text-[0.8125rem] text-muted-foreground">
              {both(tender, "agency")}
              {tender.value && <span className="md:hidden"> · {sar(tender.value)}</span>}
            </p>
            {lastResult?.decision && (
              <DecisionLabel decision={lastResult.decision} className="mt-1 text-[0.8125rem] sm:hidden" />
            )}
          </div>
        </div>
      </TableCell>
      <TableCell className="hidden text-end tabular-nums md:table-cell">
        {tender.value ? sar(tender.value) : <span className="text-muted-foreground">{t("Not written")}</span>}
      </TableCell>
      <TableCell className="hidden ps-8 md:table-cell">
        {tender.closing ? (
          <div className="grid">
            <span className="tabular-nums">{day(tender.closing)}</span>
            <DaysLeft until={tender.closing} />
          </div>
        ) : (
          <span className="text-muted-foreground">{t("Not written")}</span>
        )}
      </TableCell>
      <TableCell className="hidden sm:table-cell">
        {lastResult?.decision ? (
          <DecisionLabel decision={lastResult.decision} />
        ) : (
          <span className="text-muted-foreground">{t("Not checked yet")}</span>
        )}
      </TableCell>
      <TableCell className="hidden lg:table-cell">{lastRun && <StatusBadge status={lastRun.status} />}</TableCell>
      <TableCell className="pe-3">
        <ChevronRight
          className="size-4 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5"
          aria-hidden
        />
      </TableCell>
    </TableRow>
  );
}
