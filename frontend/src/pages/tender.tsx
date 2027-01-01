/** One tender: read the real document, start the agent, or open an earlier evaluation. */
import { ExternalLink } from "lucide-react";
import { TenderDocument } from "@/components/document/document-sheet";
import { DaysLeft } from "@/components/shared/deadline";
import { EvaluationList } from "@/components/shared/evaluation-list";
import { ErrorMessage, LoadingPage } from "@/components/shared/feedback";
import { Fact, FactRow, PageHeader, Section } from "@/components/shared/page";
import { StartAgentButton } from "@/components/shared/start-agent-button";
import { useData, type Settings, type Tender } from "@/lib/api";
import { both, day, sar, t } from "@/lib/i18n";

export default function TenderPage({ id, settings }: { id: string; settings: Settings | null }) {
  const { data: tender, error } = useData<Tender>(`/tenders/${id}`);
  if (!tender) return error ? <ErrorMessage text={error} /> : <LoadingPage />;

  const origin = tender.reference
    ? t("Reference {n}", { n: tender.reference })
    : tender.source
      ? t("Public document")
      : t("Your file");
  return (
    <div className="grid gap-6">
      <PageHeader
        title={both(tender, "title")}
        logoOf={tender}
        description={
          <span className="flex flex-wrap items-center gap-x-2">
            <span>
              {both(tender, "agency")} · <bdi>{origin}</bdi>
            </span>
            {tender.source && (
              <a
                href={tender.source}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-brand underline-offset-4 hover:underline"
              >
                {t("See it on their website")} <ExternalLink className="size-3.5" aria-hidden />
              </a>
            )}
          </span>
        }
      />
      {tender.practice && (
        <p className="rounded-xl bg-muted px-4 py-3 text-sm">
          {t("This is an example, made for this demo. {name} did not write or publish it.", {
            name: both(tender, "agency"),
          })}
        </p>
      )}
      <FactRow>
        <Fact name={t("Value")}>{tender.value ? sar(tender.value) : t("We name the price")}</Fact>
        {tender.months && <Fact name={t("Contract length")}>{t("{n} months", { n: tender.months })}</Fact>}
        <Fact name={t("Requirements")}>{tender.requirements.length || t("The agent finds them")}</Fact>
        {tender.issued && <Fact name={t("Published")}>{day(tender.issued)}</Fact>}
        <Fact name={t("Closes")}>
          {tender.closing ? (
            <span className="flex flex-wrap items-baseline gap-x-2">
              {day(tender.closing)} <DaysLeft until={tender.closing} />
            </span>
          ) : (
            t("Not written")
          )}
        </Fact>
      </FactRow>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-8">
        <aside className="grid content-start gap-8 lg:order-2">
          <Section title={tender.runs.length ? t("Check it again") : t("Should we bid?")}>
            <p className="mb-4 text-sm text-pretty text-muted-foreground">
              {t("The agent reads this document, then checks our people, certificates and costs.")}{" "}
              {t("It takes under a minute, and you see every step.")}
            </p>
            <StartAgentButton tenderId={tender.id} settings={settings} size="lg" className="w-full" />
            {settings && (
              <p className="mt-3 text-xs text-muted-foreground">
                {settings.live_ready
                  ? t("The AI model {model} does the thinking.", { model: settings.model })
                  : t(
                      "There is no OpenAI key, so simple built-in rules do the thinking. The tools, the checks and the record are real.",
                    )}
              </p>
            )}
          </Section>
          {tender.runs.length > 0 && (
            <Section title={t("Earlier analyses")} className="border-t pt-7">
              <EvaluationList evaluations={tender.runs} />
            </Section>
          )}
        </aside>
        <div className="h-[80vh] min-h-[28rem] lg:sticky lg:top-20 lg:h-[calc(100svh-7rem)]">
          <TenderDocument tender={tender} />
        </div>
      </div>
    </div>
  );
}
