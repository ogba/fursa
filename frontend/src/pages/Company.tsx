import { useEffect, useRef, useState } from "react";
import { api, useAction, useData } from "../api";
import { day, list, num, pct, t, tx, type Text } from "../i18n";
import type { App } from "../main";
import { Loading, Note, Own, Problem, Source, StateIcon, Title } from "../ui";
import * as words from "../words";

type Kind = "text" | "number" | "date" | "yes" | "list" | "team";
type Field = [key: string, label: Text, type: Kind];
type Section = { kind: string; title: Text; why: Text; prefix?: string; fields: Field[] };

const ABOUT: Section = { kind: "profile", title: "Company information", why: "Reports show this name. Your services explain which tenders suit you.",
  fields: [["name", "Name", "text"], ["city", "City", "text"], ["about", "About", "text"], ["services", "Services", "list"]] };
const MONEY: Section = { kind: "finance", title: "Money rules", why: "Fursa uses these to calculate every cost, and to say if the profit is good enough.",
  fields: [["overhead_pct", "Overhead (%)", "number"], ["contingency_pct", "Reserve for surprises (%)", "number"], ["guarantee_pct", "Bank guarantee (%)", "number"], ["min_margin_pct", "Lowest margin we accept (%)", "number"], ["cost_increase_pct", "Cost increase (%)", "number"]] };
const LISTS: Section[] = [
  { kind: "employees", title: "Team", prefix: "E", why: "Tenders ask for a number of people in each job. Only free people are counted.", fields: [["name", "Name", "text"], ["role", "Job", "text"], ["skills", "Skills", "list"], ["monthly_cost", "Cost per month (SAR)", "number"], ["available", "Free", "yes"]] },
  { kind: "certifications", title: "Certificates", prefix: "C", why: "An expired certificate counts as missing.", fields: [["name", "Name", "text"], ["valid_until", "Valid until", "date"]] },
  { kind: "projects", title: "Past projects", prefix: "P", why: "They prove our experience. Only finished projects are counted.", fields: [["name", "Name", "text"], ["fields", "Fields", "list"], ["year", "Year", "number"], ["value", "Value (SAR)", "number"], ["completed", "Finished", "yes"]] },
  { kind: "partners", title: "Partners", prefix: "R", why: "A partner can cover what we lack, if the law allows its share.", fields: [["name", "Name", "text"], ["certifications", "Certificates", "list"], ["team", "Team", "team"], ["share_pct", "Share of the work (%)", "number"], ["available", "Available", "yes"], ["note", "Note", "text"]] },
];

const show = (value: any, type: Kind) => type === "yes" ? (value ? t("Yes") : t("No")) : type === "list" ? list(value.map(tx)) : type === "team" ? list(Object.entries(value).map(([job, n]) => `${n} ${tx(job)}`))
  : type === "date" ? day(value) : type === "number" && value > 9999 ? num(value) : tx(String(value));
/** The same value as text you can edit. */
const write = (value: any, type: Kind) => type === "yes" ? value : type === "list" ? value.join(", ") : type === "team" ? Object.entries(value).map(([job, n]) => `${n} ${job}`).join(", ") : String(value);
function read(text: string, type: Kind) {
  if (type === "list") return text.split(/[,،]/).map((x) => x.trim()).filter(Boolean);
  if (type === "team") return Object.fromEntries(text.split(/[,،]/).map((x) => x.trim().match(/^(\d+)\s+(.+)$/)).filter(Boolean).map((m) => [m![2], Number(m![1])]));
  return type === "number" ? Number(text) : text;
}

/** What is complete, and what needs a look. Everything is counted from the data on this page. */
function checklist(c: any): [boolean, string][] {
  const today = new Date().toISOString().slice(0, 10), soon = new Date(Date.now() + 90 * 864e5).toISOString().slice(0, 10);
  const expired = c.certifications.filter((x: any) => x.valid_until < today), ending = c.certifications.filter((x: any) => x.valid_until >= today && x.valid_until < soon);
  const free = c.employees.filter((x: any) => x.available).length, finished = c.projects.filter((x: any) => x.completed).length, partners = c.partners.filter((x: any) => x.available).length;
  return [
    [Boolean(c.profile.name && c.profile.about && c.profile.services.length), t("Company information is filled in")],
    [free > 0, t("People who are free now: {n} of {total}", { n: free, total: c.employees.length })],
    [c.certifications.length > 0 && !expired.length, expired.length ? t("Expired certificates: {names}", { names: list(expired.map((x: any) => tx(x.name))) }) : t("Valid certificates: {n}", { n: c.certifications.length })],
    [!ending.length, ending.length ? t("Expire within 90 days: {names}", { names: list(ending.map((x: any) => tx(x.name))) }) : t("No certificate expires in the next 90 days")],
    [finished > 0, t("Finished projects: {n}", { n: finished })],
    [partners > 0, t("Available partners: {n}", { n: partners })],
    [c.finance.min_margin_pct > 0, t("Lowest margin we accept: {n}", { n: pct(c.finance.min_margin_pct) })],
  ];
}

export default function Company({ app }: { app: App }) {
  const { data, error, reload } = useData("/company");
  const [editing, setEditing] = useState("");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const can = app.role === "analyst", props = { can, editing, setEditing, reload };
  const part = (s: Section, rows: any[]) => <section key={s.kind} id={s.kind} className="card"><h2>{t(s.title)}</h2><p className="quiet">{t(s.why)}</p><Rows {...s} rows={rows} {...props} /></section>;
  return <>
    <Title note={<><Own>{data.profile.name}</Own>. {t("Fursa compares every tender with this information.")} <Source of="simulated" /></>}>{t("Company profile")}</Title>
    {!can && <Note>{t("Only the analyst can change this page.")} <button className="link" onClick={() => app.setRole("analyst")}>{t("Switch to the analyst view")}</button></Note>}
    <section className="card"><h2>{t("Is the profile complete?")}</h2><ul className="why">{checklist(data).map(([ok, text]) => <li key={text}><StateIcon state={ok ? "done" : "attention"} /><span>{text}</span></li>)}</ul>
      <p className="quiet">{t("A change here is used by the next analysis. Old evaluations keep the data they were based on.")} {t("Tenders are matched with this sector: {names}.", { names: list(data.profile.sectors.map(words.sector)) })}</p></section>
    {part(ABOUT, [data.profile])}
    {LISTS.map((s) => part(s, data[s.kind]))}
    {part(MONEY, [data.finance])}
    <section className="card"><h2>{t("Ways to deliver")}</h2><p className="quiet">{t("When the profit is too low, Fursa compares these ways of doing the work.")}</p>
      <table className="rows"><thead><tr><th>{t("Name")}</th><th>{t("Team cost compared with the standard team")}</th></tr></thead><tbody>{data.finance.delivery_options.map((o: any) => <tr key={o.id}><td data-label={t("Name")}>{tx(o.name)}</td><td data-label={t("Team cost")}>{pct(Math.round(o.labour_factor * 100))}</td></tr>)}</tbody></table></section>
  </>;
}

type Shared = { can: boolean; editing: string; setEditing: (k: string) => void; reload: () => void };

function Rows({ kind, rows, fields, prefix, can, editing, setEditing, reload }: Section & { rows: any[] } & Shared) {
  const next = `${prefix}${Math.max(0, ...rows.map((r) => Number(String(r.id ?? "").slice(1)) || 0)) + 1}`;
  const blank = { id: next, ...Object.fromEntries(fields.map(([k, , type]) => [k, type === "yes" ? true : type === "list" ? [] : type === "team" ? {} : type === "number" ? 0 : ""])) };
  const all = editing === `${kind}/${next}` ? [...rows, blank] : rows;
  const box = useRef<HTMLDivElement>(null), last = useRef("");
  useEffect(() => {  // the keyboard goes into the form, and back to its button afterwards
    if (editing.startsWith(`${kind}/`)) { last.current = editing; box.current?.querySelector<HTMLElement>(".editform input")?.focus(); }
    else if (last.current) { if (!editing) (box.current?.querySelector<HTMLElement>(`[data-key="${last.current}"]`) ?? box.current?.querySelector<HTMLElement>(":scope > button"))?.focus(); last.current = ""; }
  }, [editing, kind]);
  return <div ref={box}><table className="rows"><thead><tr>{fields.map(([k, label]) => <th key={k}>{t(label)}</th>)}{can && <th><span className="sr">{t("Edit")}</span></th>}</tr></thead>
    <tbody>{all.map((row) => { const key = `${kind}/${row.id ?? kind}`; return editing === key
      ? <tr key={key} className="editing"><td colSpan={fields.length + 1}><EditForm path={key} row={row} fields={fields} canDelete={Boolean(prefix) && row !== blank} close={(changed) => { setEditing(""); if (changed) reload(); }} /></td></tr>
      : <tr key={key}>{fields.map(([k, label, type]) => <td key={k} data-label={t(label)}><Own>{show(row[k], type)}</Own></td>)}{can && <td><button className="link" data-key={key} onClick={() => setEditing(key)}>{t("Edit")}<span className="sr"> {row.name}</span></button></td>}</tr>; })}</tbody></table>
    {can && prefix && <button onClick={() => setEditing(`${kind}/${next}`)}>{t("Add")}</button>}</div>;
}

function EditForm({ path, row, fields, canDelete, close }: { path: string; row: any; fields: Field[]; canDelete: boolean; close: (changed: boolean) => void }) {
  const [draft, setDraft] = useState<Record<string, any>>(Object.fromEntries(fields.map(([k, , type]) => [k, write(row[k], type)])));
  const { busy, error, run } = useAction();
  const save = () => run(async () => {
    const values = Object.fromEntries(fields.map(([k, , type]) => [k, type === "yes" ? draft[k] : read(draft[k], type)]));
    await api(`/company/${path}`, "PUT", { ...row, ...values });
    close(true);
  });
  return <form className="editform" onSubmit={(e) => { e.preventDefault(); save(); }}>
    {fields.map(([k, label, type]) => type === "yes" ? <label key={k} className="tick"><input type="checkbox" checked={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.checked })} />{t(label)}</label>
      : <label key={k}>{t(label)}{(type === "list" || type === "team") && <small>{type === "team" ? t("For example: 4 Cloud Engineer, 2 Data Engineer") : t("Put a comma between them")}</small>}
        <input type={type === "number" || type === "date" ? type : "text"} step="any" dir="auto" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} /></label>)}
    <div className="buttons"><button className="main" disabled={busy}>{t("Save")}</button><button type="button" onClick={() => close(false)}>{t("Cancel")}</button>
      {canDelete && <button type="button" className="danger" disabled={busy} onClick={() => confirm(t("Delete {name}?", { name: row.name })) && run(async () => { await api(`/company/${path}`, "DELETE"); close(true); })}>{t("Delete")}</button>}</div>
    <Problem text={error} /></form>;
}
