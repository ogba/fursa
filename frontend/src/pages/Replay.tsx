import { useEffect, useState } from "react";
import { useData } from "../api";
import { t, time } from "../i18n";
import { buildRounds } from "../lib/journey";
import type { App } from "../main";
import { Checklist, Decision } from "../tender/Summary";
import Workflow from "../tender/Workflow";
import { Agency, Loading, Note, Problem, TenderName, Title } from "../ui";

/** Plays a stored analysis slowly. Nothing runs, and the page says so all the time. */
export default function Replay({ id, app }: { id: string; app: App }) {
  const { data, error } = useData(`/scenarios/${id}/recording`);
  const [shown, setShown] = useState(0);
  const events = data?.events ?? [];
  useEffect(() => {
    if (shown >= events.length) return;
    const gap = shown ? Date.parse(events[shown].at) - Date.parse(events[shown - 1].at) : 0;
    const timer = setTimeout(() => setShown(shown + 1), Math.min(2500, Math.max(350, gap)));
    return () => clearTimeout(timer);
  }, [shown, events]);
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const done = shown >= events.length;
  const rounds = buildRounds({ ...data, status: done ? "draft" : "running" }, events.slice(0, shown), app.goodFit), round = rounds.at(-1)!;
  return <>
    <Title crumbs={[[t("Guided demo"), "#/demo"]]} note={<Agency of={data} />}
      side={<><button onClick={() => setShown(0)}>{t("Play again")}</button>{!done && <button onClick={() => setShown(events.length)}>{t("Skip to the end")}</button>}</>}><TenderName of={data} /></Title>
    <Note><b>{t("This is a recording.")}</b> {data.mode === "live" ? t("Made on {date} with the AI model. Nothing is running now.", { date: time(data.recorded_at) }) : t("Made on {date} with the built-in rules. Nothing is running now, and it plays slower than the real analysis.", { date: time(data.recorded_at) })}</Note>
    {done && round.result ? <Decision result={round.result} law={data.law} requirements={data.requirements} facts={round.facts} /> : <section className="card"><h2>{t("Analyzing the tender")}</h2><Checklist steps={round.steps} /></section>}
    {done && <Workflow rounds={rounds} />}
  </>;
}
