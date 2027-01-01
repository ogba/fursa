/** Page 1: the tenders that need you now, and below them every tender in one table. */
import { ChevronRight, Plus, Search } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { AddTenderDialog } from "@/components/document/add-tender-dialog";
import { DecisionBlock, StatusBadge } from "@/components/shared/badges";
import { DaysLeft } from "@/components/shared/deadline";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { OrganizationLogo } from "@/components/shared/organization-logo";
import { PageHeader } from "@/components/shared/page";
import { TenderJourney } from "@/components/shared/tender-journey";
import { TenderStage } from "@/components/shared/tender-stage";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useData, type Settings, type Tender } from "@/lib/api";
import { both, day, sar, t } from "@/lib/i18n";

type Filter = "all" | "real" | "practice" | "own";

const kindOf = (tender: Tender): Filter => (tender.own_file ? "own" : tender.practice ? "practice" : "real");

export default function TendersPage({ settings }: { settings: Settings | null }) {
  const { data: tenders, error } = useData<Tender[]>("/tenders");
  const [filter, setFilter] = useState<Filter>("all");
  const [searchText, setSearchText] = useState("");
  const [isAdding, setIsAdding] = useState(false);

  if (!tenders) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const count = (kind: Filter) => tenders.filter((tender) => kind === "all" || kindOf(tender) === kind).length;
  const filters: [Filter, string][] = [
    ["all", t("All")],
    ["real", t("Public")],
    ["practice", t("Examples")],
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
        title={t("Which tenders should we bid for?")}
        description={t("Choose a tender. The agent checks it against our company and tells you if we should bid.")}
        actions={
          <Button onClick={() => setIsAdding(true)}>
            <Plus data-icon="inline-start" aria-hidden /> {t("Add a tender")}
          </Button>
        }
      />
      <TenderStage tenders={tenders} settings={settings} />
      <TenderJourney />
      <section className="mt-2">
        <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-3">
          <h2 className="text-2xl font-normal tracking-[-0.03em]">{t("All tenders")}</h2>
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
          <TendersTable key={filter} tenders={visibleTenders} />
        ) : (
          <Empty className="border">
            <EmptyHeader>
              <EmptyTitle>{t("Nothing found")}</EmptyTitle>
              <EmptyDescription>{t("Try another word, or add your own tender.")}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        )}
      </section>
      <AddTenderDialog isOpen={isAdding} setIsOpen={setIsAdding} />
    </div>
  );
}

function TendersTable({ tenders }: { tenders: Tender[] }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="ps-4 md:ps-5">{t("Tender")}</TableHead>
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
          {tenders.map((tender, i) => (
            <TenderRow key={tender.id} tender={tender} order={i} />
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

const MotionRow = motion.create(TableRow);

function TenderRow({ tender, order }: { tender: Tender; order: number }) {
  const lastResult = tender.runs.find((run) => run.decision);
  const lastRun = tender.runs[0];
  return (
    <MotionRow
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(order, 9) * 0.035, duration: 0.3, ease: "easeOut" }}
      className="group relative"
    >
      <TableCell className="py-3.5 ps-4 whitespace-normal md:ps-5">
        <div className="flex items-center gap-4">
          <OrganizationLogo
            of={tender}
            className="size-12 rounded-xl p-1.5 transition-transform duration-300 group-hover:scale-105"
          />
          <div className="min-w-0">
            {/* the link covers the whole row */}
            <a
              href={`#/tenders/${tender.id}`}
              className="text-base font-medium outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-inset"
            >
              {both(tender, "title")}
            </a>
            <p className="text-[0.8125rem] text-muted-foreground">
              {both(tender, "agency")}
              {tender.sector && ` · ${both(tender, "sector")}`}
              {tender.value && <span className="whitespace-nowrap md:hidden"> · {sar(tender.value)}</span>}
            </p>
            {lastResult?.decision && <DecisionBlock decision={lastResult.decision} className="mt-2 sm:hidden" />}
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
          <DecisionBlock decision={lastResult.decision} />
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
    </MotionRow>
  );
}
