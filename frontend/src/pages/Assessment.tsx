import { useEffect, useState } from "react";
import { api, useAction, useData, type Role } from "../api";
import { Arabic, Loading, Problem, Status, Title } from "../parts";
import Recommendation from "../Recommendation";
import Steps from "../Steps";
import WhatIf from "../WhatIf";
import { day } from "../words";

export default function Assessment({ id, role, live }: { id: string; role: Role; live: boolean }) {
  const { data: run, error, reload, setData } = useData(`/assessments/${id}`);
  const [events, setEvents] = useState<any[]>([]);
  const action = useAction();
  const status = run?.status;
  const working = status === "running";

  // Listen while the agent works. The browser reconnects by itself and asks only for what it missed.
  useEffect(() => {
    if (!status) return;
    const source = new EventSource(`/api/assessments/${id}/events`);
    source.onmessage = (message) => {
      const event = JSON.parse(message.data);
      setEvents((old) => (old.some((e) => e.id === event.id) ? old : [...old, event]));
    };
    source.addEventListener("done", () => { source.close(); if (status === "running") reload(); });
    return () => source.close();
  }, [id, status, reload]);

  if (!run) return error ? <Problem text={error} /> : <Loading />;
  const send = (path: string, body?: object) => action.run(async () => setData(await api(`/assessments/${id}/${path}`, "POST", body)));
  const tokens = (run.usage.input ?? 0) + (run.usage.output ?? 0);

  return <>
    <Title note={<><Arabic>{run.agency}</Arabic> · <a href={`#/tenders/${run.ref}`}>Tender {run.ref}</a> · Version {run.version}</>}
      side={<div className="side"><Status is={run.status} /><span className={`mode ${run.mode}`}>{run.mode === "live" ? "OpenAI model" : "Offline rules, no AI model"}</span>{run.sample && <span className="source simulated">Sample</span>}</div>}>
      <Arabic>{run.title}</Arabic></Title>
    <Problem text={action.error || run.error} />
    {["interrupted", "failed"].includes(run.status) && role === "analyst" &&
      <p><button className="main" disabled={action.busy} onClick={() => send("continue")}>Continue from the last saved step</button></p>}

    <div className="two wide">
      <div>
        {run.result && !working ? <>
          <Decide run={run} role={role} busy={action.busy} send={send} />
          <Recommendation result={run.result} requirements={run.requirements} articles={run.articles} />
          <p><a href={`/api/assessments/${id}/report`} target="_blank" rel="noreferrer">Open the report to print or save as PDF</a></p>
          <WhatIf run={run} role={role} live={live} />
        </> : <section className="waiting"><h2>{working ? "The agent is working" : "No recommendation yet"}</h2>
          <p>{working ? "It reads the tender, checks our company and the law, then writes a recommendation. You can leave this page. The work continues." : "The steps so far are saved."}</p></section>}
      </div>
      <aside>
        <h2>What the agent did</h2>
        <Steps events={events} working={working} />
        <p className="quiet">{run.seconds > 0 && `${run.seconds} seconds. `}{run.mode === "live" ? `${run.usage.calls ?? 0} OpenAI calls, ${tokens.toLocaleString("en")} tokens, about $${run.cost.toFixed(3)}.` : "No OpenAI calls."}</p>
      </aside>
    </div>
  </>;
}

function Decide({ run, role, busy, send }: { run: any; role: Role; busy: boolean; send: (path: string, body?: object) => void }) {
  const [note, setNote] = useState("");
  const past = run.decisions.map((d: any, i: number) => <p key={i} className="quiet">
    {({ approve: "Approved", reject: "Rejected", investigate: "Asked for more work" } as any)[d.action]} on {day(d.at)}{d.note && `: “${d.note}”`}</p>);
  if (run.status === "draft") return <section className="decide">{past}<p>Read the recommendation. If you agree, send it to the manager.</p>
    <button className="main" disabled={busy || role !== "analyst"} onClick={() => send("submit")}>Send for approval</button>{role !== "analyst" && <small> Only the analyst can send it.</small>}</section>;
  if (run.status !== "pending") return <section className="decide">{past}</section>;
  if (role !== "manager") return <section className="decide">{past}<p>Waiting for the manager. Switch to Manager at the top to decide.</p></section>;
  return <section className="decide">{past}
    <label>Note for the team<textarea rows={2} value={note} dir="auto" onChange={(e) => setNote(e.target.value)} placeholder="Needed if you reject or ask for more work" /></label>
    <div className="buttons">
      <button className="main" disabled={busy} onClick={() => send("decide", { action: "approve", note })}>Approve</button>
      <button disabled={busy || !note.trim()} onClick={() => send("decide", { action: "investigate", note })}>Ask for more work</button>
      <button disabled={busy || !note.trim()} onClick={() => send("decide", { action: "reject", note })}>Reject</button>
    </div></section>;
}
