import { useEffect, useState } from "react";
import { useData } from "../api";
import { Arabic, Loading, Problem, Title } from "../parts";
import Recommendation from "../Recommendation";
import Steps from "../Steps";
import { time } from "../words";

/** Plays a stored run. Nothing is called, and the page says so all the time. */
export default function Replay({ id }: { id: string }) {
  const { data, error } = useData(`/scenarios/${id}/recording`);
  const [shown, setShown] = useState(0);
  const events = data?.events ?? [];
  useEffect(() => {
    if (shown >= events.length) return;
    const gap = shown ? Date.parse(events[shown].at) - Date.parse(events[shown - 1].at) : 0;
    const timer = setTimeout(() => setShown(shown + 1), Math.min(2500, Math.max(250, gap)));
    return () => clearTimeout(timer);
  }, [shown, events]);
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const done = shown >= events.length;
  return <>
    <p className="replay" role="note"><b>Replay.</b> Recorded {time(data.recorded_at)} with {data.mode === "live" ? "a real OpenAI run" : "the offline rules, no AI model"}. Nothing is running now.</p>
    <Title side={<div className="buttons"><button onClick={() => setShown(0)}>Play again</button>{!done && <button onClick={() => setShown(events.length)}>Skip to the end</button>}</div>}><Arabic>{data.title}</Arabic></Title>
    <div className="two wide">
      <div>{done ? <Recommendation result={data.result} requirements={data.requirements} articles={data.articles} /> : <section className="waiting"><h2>Playing the recording</h2></section>}</div>
      <aside><h2>What the agent did</h2><Steps events={events.slice(0, shown)} working={false} /></aside>
    </div>
  </>;
}
