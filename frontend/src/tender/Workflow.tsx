import { ArrowRight, ChevronDown, RotateCcw } from "lucide-react";
import { useState } from "react";
import { t } from "../i18n";
import { stateName, stepLabel, type Round, type State, type Step, type StepId } from "../lib/journey";
import { Badge, Own, StateIcon } from "../ui";

/** The picture of what happened for this tender. Each box is a button that opens its details. */
export default function Workflow({ rounds, link }: { rounds: Round[]; link?: (tab: string) => string }) {
  return <>
    <div className="legend"><p>{t("Choose a step to see what was checked and what was found. Fursa picks the order itself, so this picture groups the work and does not show an exact order.")}</p>
      <ul>{(["done", "active", "attention", "failed", "pending"] as State[]).map((s) => <li key={s}><StateIcon state={s} plain /> {stateName(s)}</li>)}</ul></div>
    {rounds.map((round, i) => i < rounds.length - 1
      ? <details key={i} className="oldround"><summary><b>{t("Round {n}", { n: round.number })}</b> {t("Earlier analysis")}</summary><Diagram round={round} link={link} /></details>
      : <Diagram key={i} round={round} link={link} />)}
  </>;
}

function Diagram({ round, link }: { round: Round; link?: (tab: string) => string }) {
  const [open, setOpen] = useState<StepId | "">("");
  const names = Object.fromEntries(round.steps.map((s) => [s.id, s.title]));
  const phases = [t("Understand the tender"), t("Check our company and the law"), t("Close the gaps and check the money"), t("Decide")];
  return <div className="flow">
    {round.question && <p className="loop"><RotateCcw size={16} aria-hidden /><span><b>{t("Round {n}", { n: round.number })}</b>. {t("The manager asked")}: <Own>{round.question}</Own></span></p>}
    {phases.map((name, i) => {
      const steps = round.steps.filter((s) => s.phase === i + 1), chosen = steps.find((s) => s.id === open);
      return <section key={name} className="phase"><h2><span>{i + 1}</span>{name}{i === 1 && <small>{t("Side by side")}</small>}</h2>
        <ul className={i === 1 ? "side-by-side" : "in-line"}>{steps.map((s, n) => <li key={s.id}>
          {i !== 1 && n > 0 && <ArrowRight className="turn arrow" size={18} aria-hidden />}
          <button className={`node ${s.state}`} aria-expanded={open === s.id} aria-controls={`about-${round.number}-${i}`} onClick={() => setOpen(open === s.id ? "" : s.id)}>
            <span className="nodetop"><StateIcon state={s.state} plain /><b>{s.title}</b><ChevronDown size={15} aria-hidden className="chev" /></span>
            <span className="nodestate">{stepLabel(s)}{s.optional && ` · ${t("optional")}`}{s.again && ` · ${t("checked again")}`}</span>
            {s.line && <span className="nodeline"><Own>{s.line}</Own></span>}
          </button></li>)}</ul>
        <div id={`about-${round.number}-${i}`}>{chosen && <About step={chosen} names={names} link={link} />}</div>
      </section>;
    })}
  </div>;
}

function About({ step: s, names, link }: { step: Step; names: Record<string, string>; link?: (tab: string) => string }) {
  return <div className="about" role="region" aria-label={s.title}>
    <h3>{s.title} <Badge state={s.state}>{stepLabel(s)}</Badge></h3>
    <dl>
      <dt>{t("What we check")}</dt><dd>{s.what}</dd>
      <dt>{t("Why it matters")}</dt><dd>{s.why}</dd>
      <dt>{t("What was found")}</dt><dd>{s.findings.length ? <ul className="why">{s.findings.map((f) => <li key={f.text}>{f.ok !== null && <StateIcon state={f.ok ? "done" : "failed"} />}<span>{f.text}</span></li>)}</ul> : s.line || t("Nothing yet.")}</dd>
      <dt>{t("What comes next")}</dt><dd>{s.next}</dd>
      {s.needs.length > 0 && <><dt>{t("Depends on")}</dt><dd>{s.needs.map((n) => names[n]).join(" · ")}</dd></>}
    </dl>
    {s.tab && link && s.tab !== "summary" && <a href={link(s.tab)}>{t("See the evidence")} <ArrowRight size={15} aria-hidden className="turn" /></a>}
  </div>;
}
