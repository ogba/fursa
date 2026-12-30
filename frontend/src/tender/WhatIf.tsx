import { X } from "lucide-react";
import { useRef, useState } from "react";
import { useData } from "../api";
import { t, tx } from "../i18n";
import { Loading, Own, Problem } from "../ui";
import * as words from "../words";
import StartButton from "./StartButton";
import type { View } from "./Workspace";

/** Change something for one new version. The saved company data stays the same. */
export default function WhatIf({ run, app }: View) {
  const { data: company, error } = useData("/company");
  const form = useRef<HTMLFormElement>(null);
  const [people, setPeople] = useState<Record<string, string>>(Object.fromEntries(Object.entries(run.changes.unavailable_people).map(([job, n]) => [job, String(n)])));  // text, so a number can be cleared while typing
  const [cost, setCost] = useState(String(run.changes.cost_increase_pct));
  const [certificates, setCertificates] = useState<string[]>(run.changes.removed_certifications);
  const [partners, setPartners] = useState<string[]>(run.changes.unavailable_partners);
  const [extra, setExtra] = useState(run.changes.extra_requirement);
  if (!company) return error ? <Problem text={error} /> : <Loading />;

  const free: Record<string, number> = {};
  for (const e of company.employees) if (e.available) free[e.role] = (free[e.role] ?? 0) + 1;
  const toggle = (items: string[], item: string) => (items.includes(item) ? items.filter((x) => x !== item) : [...items, item]);
  const changes = {
    unavailable_people: Object.fromEntries(Object.entries(people).map(([job, n]) => [job, Number(n)]).filter(([, n]) => n)), cost_increase_pct: Number(cost) || 0, removed_certifications: certificates, unavailable_partners: partners, extra_requirement: extra,
  };

  return <>
    <section className="card"><h2>{t("What if something changes?")}</h2>
      <p>{t("Change something and analyze again. You get a new version to compare. This version and the company profile stay as they are.")}</p>
      <form ref={form} onSubmit={(e) => e.preventDefault()}><div className="whatif">
        <fieldset><legend>{t("People who become busy")}</legend>
          {Object.entries(people).map(([name, n]) => <div key={name} className="line"><label>{tx(name)}
            <input type="number" min={1} max={free[name] ?? 0} required value={n} onChange={(e) => setPeople({ ...people, [name]: e.target.value })} /></label>
            <button type="button" className="icon" aria-label={t("Remove {name}", { name: tx(name) })} onClick={() => { const { [name]: _, ...rest } = people; setPeople(rest); }}><X size={16} aria-hidden /></button></div>)}
          <select aria-label={t("Choose a job")} value="" onChange={(e) => { if (e.target.value) setPeople({ ...people, [e.target.value]: "1" }); }}>
            <option value="">{t("Choose a job…")}</option>{Object.entries(free).filter(([name]) => !(name in people)).map(([name, n]) => <option key={name} value={name}>{tx(name)} ({t("{n} free", { n })})</option>)}</select>
        </fieldset>
        <fieldset><legend>{t("Certificates we lose")}</legend>{company.certifications.map((c: any) => <label key={c.id} className="tick">
          <input type="checkbox" checked={certificates.includes(c.name)} onChange={() => setCertificates(toggle(certificates, c.name))} />{tx(c.name)}</label>)}</fieldset>
        <fieldset><legend>{t("Partners who can't join")}</legend>{company.partners.map((p: any) => <label key={p.id} className="tick">
          <input type="checkbox" checked={partners.includes(p.id)} onChange={() => setPartners(toggle(partners, p.id))} /><Own>{p.name}</Own></label>)}</fieldset>
        <div>
          <label>{t("Costs go up by (%)")}<input type="number" min={-50} max={200} step="any" value={cost} onChange={(e) => setCost(e.target.value)} /></label>
          <label>{t("A new requirement")}<textarea rows={3} dir="auto" value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="The bidder must hold a CMMI Level 3 certificate." /></label>
        </div>
      </div>
      <StartButton body={{ ref: run.ref, changes, scenario: run.scenario }} app={app} label="Analyze again with these changes" ready={() => form.current!.reportValidity()} /></form>
    </section>
    <Compare run={run} />
  </>;
}

function Compare({ run }: { run: any }) {
  const others = run.versions.filter((v: any) => v.id !== run.id && v.decision);
  const before = others.filter((v: any) => v.version < run.version).at(-1) ?? others[0];
  const [chosen, setChosen] = useState(before?.id);
  if (!before) return null;
  return <section className="card"><h2>{t("Compare versions")}</h2>
    <label className="inline">{t("Compare version {n} with", { n: run.version })} <select value={chosen} onChange={(e) => setChosen(e.target.value)}>{others.map((v: any) => <option key={v.id} value={v.id}>{t("Version {n}", { n: v.version })}</option>)}</select></label>
    <Table old={others.find((v: any) => v.id === chosen) ?? before} run={run} /></section>;
}

/** The server writes names like "Requirement M3" and "Margin". */
const name = (text: string) => text.startsWith("Requirement ") ? t("Requirement {id}", { id: text.slice(12) }) : tx(text);

function Table({ old, run }: { old: any; run: any }) {
  const { data, error } = useData<any[]>(`/compare?old=${old.id}&new=${run.id}`);
  if (!data) return <Problem text={error} />;
  const value = (row: any, side: "old" | "new") => row.name === "What changed" ? words.changes((side === "old" ? old : run).changes, run.partner_names) : words.compared(row[side]);
  return <table className="compare"><thead><tr><td /><th>{t("Version {n}", { n: old.version })}</th><th>{t("Version {n}", { n: run.version })}</th></tr></thead>
    <tbody>{data.map((r) => <tr key={r.name} className={r.changed ? "changed" : ""}><th scope="row">{name(r.name)}</th><td><Own>{value(r, "old")}</Own></td><td><Own>{value(r, "new")}</Own>{r.changed && <span className="sr"> ({t("changed")})</span>}</td></tr>)}</tbody></table>;
}
