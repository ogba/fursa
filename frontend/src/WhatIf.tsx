import { useState } from "react";
import { useData, type Role } from "./api";
import { Problem } from "./parts";
import StartButtons from "./StartButtons";

/** Change something for one new version. The saved company data stays the same. */
export default function WhatIf({ run, role, live }: { run: any; role: Role; live: boolean }) {
  const { data: company } = useData("/company");
  const [people, setPeople] = useState<Record<string, number>>(run.changes.unavailable_people);
  const [cost, setCost] = useState(String(run.changes.cost_increase_pct));
  const [certificates, setCertificates] = useState<string[]>(run.changes.removed_certifications);
  const [partners, setPartners] = useState<string[]>(run.changes.unavailable_partners);
  const [extra, setExtra] = useState(run.changes.extra_requirement);
  const [role_, setRole_] = useState("");
  if (!company) return null;

  const free: Record<string, number> = {};
  for (const e of company.employees) if (e.available) free[e.role] = (free[e.role] ?? 0) + 1;
  const toggle = (list: string[], item: string) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  const changes = {
    unavailable_people: people, cost_increase_pct: Number(cost) || 0, removed_certifications: certificates, unavailable_partners: partners, extra_requirement: extra,
  };

  return <>
    <section className="whatif">
      <h2>What if something changes?</h2>
      <p>Change one thing and run again. You get a new version, and the old one stays.</p>
      <div className="grid">
        <fieldset><legend>People who become busy</legend>
          {Object.entries(people).filter(([, n]) => n > 0).map(([name, n]) => <label key={name} className="line">{name}
            <input type="number" min={0} max={free[name]} value={n} onChange={(e) => setPeople({ ...people, [name]: Math.max(0, Number(e.target.value)) })} /></label>)}
          <select aria-label="Choose a role" value={role_} onChange={(e) => { if (e.target.value) setPeople({ ...people, [e.target.value]: 1 }); setRole_(""); }}>
            <option value="">Add a role…</option>{Object.entries(free).filter(([name]) => !people[name]).map(([name, n]) => <option key={name} value={name}>{name} ({n} free)</option>)}</select>
        </fieldset>
        <fieldset><legend>Certificates we lose</legend>{company.certifications.map((c: any) => <label key={c.id} className="tick">
          <input type="checkbox" checked={certificates.includes(c.name)} onChange={() => setCertificates(toggle(certificates, c.name))} />{c.name}</label>)}</fieldset>
        <fieldset><legend>Partners who can't join</legend>{company.partners.map((p: any) => <label key={p.id} className="tick">
          <input type="checkbox" checked={partners.includes(p.id)} onChange={() => setPartners(toggle(partners, p.id))} />{p.name}</label>)}</fieldset>
        <div>
          <label>Costs go up by (%)<input type="number" min={-50} max={200} value={cost} onChange={(e) => setCost(e.target.value)} /></label>
          <label>A new requirement<textarea rows={3} dir="auto" value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="The bidder must hold a CMMI Level 3 certificate." /></label>
        </div>
      </div>
      <StartButtons body={{ ref: run.ref, changes, scenario: run.scenario }} role={role} live={live} label="Run again" />
    </section>
    <Compare run={run} />
  </>;
}

function Compare({ run }: { run: any }) {
  const others = run.versions.filter((v: any) => v.id !== run.id && v.decision);
  const before = others.filter((v: any) => v.version < run.version).at(-1) ?? others[0];
  const [chosen, setChosen] = useState(before?.id);
  if (!before) return null;
  return <section><h2>Compare versions</h2>
    <label>Compare version {run.version} with <select value={chosen} onChange={(e) => setChosen(e.target.value)}>{others.map((v: any) => <option key={v.id} value={v.id}>Version {v.version}</option>)}</select></label>
    <Table old={chosen} run={run} label={others.find((v: any) => v.id === chosen)?.version} /></section>;
}

function Table({ old, run, label }: { old: string; run: any; label: number }) {
  const { data, error } = useData<any[]>(`/compare?old=${old}&new=${run.id}`);
  if (!data) return <Problem text={error} />;
  return <table className="compare"><thead><tr><th></th><th>Version {label}</th><th>Version {run.version}</th></tr></thead>
    <tbody>{data.map((r) => <tr key={r.name} className={r.changed ? "changed" : ""}><th scope="row">{r.name}</th><td>{r.old}</td><td>{r.new}{r.changed && <span className="sr"> (changed)</span>}</td></tr>)}</tbody></table>;
}
