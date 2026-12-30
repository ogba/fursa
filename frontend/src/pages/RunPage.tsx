/** One analysis: first the live steps, then the result. Old ones can be played again. */
import { Download, ExternalLink, FileText, Play, Printer } from "lucide-react";
import { useEffect, useState } from "react";
import { api, useAction, useData, useRun, type Run, type Settings, type Tender } from "../lib/api";
import Flow from "../parts/Flow";
import { both, num, t, time } from "../lib/i18n";
import { PaperPanel } from "../parts/Paper";
import Result from "../parts/Result";
import Timeline from "../parts/Timeline";
import { Analyse, Loading, Problem, Status, Steps, Title } from "../parts/ui";

export default function RunPage({ id, tab, settings }: { id: string; tab: string; settings: Settings | null }) {
  const { run, steps, loaded, error, setRun } = useRun(id);
  if (!run) return error ? <Problem text={error} /> : <Loading />;
  return <Loaded {...{ run, steps, loaded, setRun, tab, settings }} />;
}

function Loaded({
  run,
  steps,
  loaded,
  setRun,
  tab,
  settings,
}: {
  run: Run;
  steps: ReturnType<typeof useRun>["steps"];
  loaded: boolean;
  setRun: (r: Run) => void;
  tab: string;
  settings: Settings | null;
}) {
  const { data: tender, error } = useData<Tender>(`/tenders/${run.tender_id}`);
  const [shown, setShown] = useState<number | null>(null); // while an old run plays again: how many steps are visible
  const { busy, error: problem, run: act } = useAction();
  const [paper, setPaper] = useState<{ page?: number; mark?: string } | null>(null);
  const playing = shown !== null;
  useEffect(() => {
    if (shown === null) return;
    const wait = setTimeout(
      () => setShown(shown >= steps.length ? null : shown + 1),
      steps[shown]?.kind === "node" ? 500 : 900,
    );
    return () => clearTimeout(wait);
  }, [shown, steps]);
  if (!tender) return error ? <Problem text={error} /> : <Loading />;

  const running = run.status === "running",
    ready = Boolean(run.result) && !running;
  const view = ready && tab !== "steps" ? "result" : "steps";
  const visible = playing ? steps.slice(0, shown) : steps;
  const tabs = (name: string, text: string) => (
    <a href={`#/runs/${run.id}/${name}`} aria-current={view === name ? "page" : undefined}>
      {text}
    </a>
  );

  return (
    <>
      <Steps now={running || !ready ? 2 : run.status === "waiting" ? 3 : 4} />
      <Title
        note={
          <>
            <Status is={run.status} />{" "}
            <span>
              {both(tender, "agency")} · {t("Analysis {n}", { n: run.number })} · {time(run.created_at)}
            </span>
          </>
        }
        logo={tender}
        side={
          <>
            <button onClick={() => setPaper({})}>
              <FileText size={17} aria-hidden /> {t("Open the document")}
            </button>
            {!running && <Analyse tender={run.tender_id} settings={settings} again />}
          </>
        }
      >
        {both(tender, "title")}
      </Title>
      {run.status === "stopped" && (
        <>
          <Problem text={run.error} />
          <p className="buttons again">
            <button
              className="main"
              disabled={busy}
              onClick={() => act(async () => setRun(await api(`/runs/${run.id}/continue`, "POST")))}
            >
              {t("Continue")}
            </button>
          </p>
        </>
      )}
      <Problem text={problem} />
      {ready && (
        <nav className="tabs" aria-label={t("This analysis")}>
          {tabs("result", t("The result"))}
          {tabs("steps", t("How the agent got there"))}
        </nav>
      )}

      {view === "result" ? (
        loaded && (
          <Result
            run={run}
            tender={tender}
            steps={steps}
            setRun={setRun}
            openAt={(page, mark) => setPaper({ page, mark })}
          />
        )
      ) : (
        <div className="live">
          <div className="stay">
            <Flow steps={visible} working={running || playing} />
            <p className="under">
              {run.mode === "live" ? t("Thinking: the AI model") : t("Thinking: built-in rules")}
              {run.usage.input ? ` · ${t("{n} tokens", { n: num(run.usage.input + run.usage.output) })}` : ""}
              {!running && ` · ${t("{n} seconds", { n: run.seconds })}`}
            </p>
            {run.trace && (
              <p className="under">
                <a href={run.trace} target="_blank" rel="noreferrer">
                  {t("See the full record in Langfuse")} <ExternalLink size={14} aria-hidden />
                </a>
              </p>
            )}
          </div>
          <section className="card" aria-live="off">
            <div className="between">
              <h2>{t("Step by step")}</h2>
              {ready && (
                <button className="small" onClick={() => setShown(playing ? null : 0)}>
                  <Play size={15} aria-hidden className="turn" /> {playing ? t("Show all steps") : t("Play it again")}
                </button>
              )}
            </div>
            <Timeline steps={visible} working={running || playing} />
            {ready && !playing && (
              <a className="button main full" href={`#/runs/${run.id}/result`}>
                {t("See the result")}
              </a>
            )}
          </section>
        </div>
      )}
      {paper && <PaperPanel tender={tender} {...paper} close={() => setPaper(null)} />}
      {view === "result" && (
        <p className="buttons files">
          <a className="button" href={`/api/runs/${run.id}/download`} download>
            <Download size={17} aria-hidden /> {t("Download everything")}
          </a>
          <button onClick={() => print()}>
            <Printer size={17} aria-hidden /> {t("Print or save as PDF")}
          </button>
          {run.trace && (
            <a className="button" href={run.trace} target="_blank" rel="noreferrer">
              <ExternalLink size={17} aria-hidden /> {t("Open in Langfuse")}
            </a>
          )}
        </p>
      )}
    </>
  );
}
