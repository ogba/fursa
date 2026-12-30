import { useState } from "react";
import { api, useAction, useData, type Role } from "../api";
import { Loading, Problem, Source, Title } from "../parts";
import { sector } from "../words";

type Field = [key: string, label: string, type: "text" | "number" | "date" | "yes" | "list" | "team"];
const LISTS: { kind: string; title: string; prefix: string; fields: Field[] }[] = [
  { kind: "employees", title: "People", prefix: "E", fields: [["name", "Name", "text"], ["role", "Role", "text"], ["skills", "Skills", "list"], ["monthly_cost", "Cost per month (SAR)", "number"], ["available", "Free", "yes"]] },
  { kind: "certifications", title: "Certificates", prefix: "C", fields: [["name", "Name", "text"], ["valid_until", "Valid until", "date"]] },
  { kind: "projects", title: "Projects", prefix: "P", fields: [["name", "Name", "text"], ["fields", "Fields", "list"], ["year", "Year", "number"], ["value", "Value (SAR)", "number"], ["completed", "Finished", "yes"]] },
  { kind: "partners", title: "Partners", prefix: "R", fields: [["name", "Name", "text"], ["certifications", "Certificates", "list"], ["team", "Team", "team"], ["share_pct", "Share of the work (%)", "number"], ["available", "Available", "yes"], ["note", "Note", "text"]] },
];
const MONEY: Field[] = [["overhead_pct", "Overhead (%)", "number"], ["contingency_pct", "Contingency (%)", "number"], ["guarantee_pct", "Guarantee (%)", "number"], ["min_margin_pct", "Lowest margin we accept (%)", "number"], ["cost_increase_pct", "Cost increase (%)", "number"]];
const ABOUT: Field[] = [["name", "Name", "text"], ["city", "City", "text"], ["about", "About", "text"], ["services", "Services", "list"]];

const show = (value: any, type: Field[2]) => type === "yes" ? (value ? "Yes" : "No") : type === "list" ? value.join(", ") : type === "team" ? Object.entries(value).map(([r, n]) => `${n} ${r}`).join(", ")
  : type === "number" && value > 9999 ? value.toLocaleString("en") : String(value);
function read(text: string, type: Field[2]) {
  if (type === "list") return text.split(",").map((x) => x.trim()).filter(Boolean);
  if (type === "team") return Object.fromEntries(text.split(",").map((x) => x.trim().match(/^(\d+)\s+(.+)$/)).filter(Boolean).map((m) => [m![2], Number(m![1])]));
  return type === "number" ? Number(text) : text;
}

export default function Company({ role }: { role: Role }) {
  const { data, error, reload } = useData("/company");
  const [editing, setEditing] = useState("");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const can = role === "analyst";
  const props = { can, editing, setEditing, reload };
  return <>
    <Title note={<><Source of="simulated" /> Changes are saved and used by the next assessment. “Reset the demo” brings the original back.</>}>{data.profile.name}</Title>
    {!can && <p className="notice">Switch to Analyst to change company data.</p>}
    <h2>About</h2><Rows kind="profile" rows={[data.profile]} fields={ABOUT} {...props} />
    <p className="quiet">Tenders are scored for this sector: {data.profile.sectors.map(sector).join(", ")}.</p>
    <h2>Money rules</h2><Rows kind="finance" rows={[data.finance]} fields={MONEY} {...props} />
    {LISTS.map((l) => <section key={l.kind}><h2>{l.title}</h2><Rows {...l} rows={data[l.kind]} {...props} /></section>)}
  </>;
}

function Rows({ kind, rows, fields, prefix, can, editing, setEditing, reload }: { kind: string; rows: any[]; fields: Field[]; prefix?: string; can: boolean; editing: string; setEditing: (k: string) => void; reload: () => void }) {
  const next = `${prefix}${Math.max(0, ...rows.map((r) => Number(String(r.id ?? "").slice(1)) || 0)) + 1}`;
  const blank = { id: next, ...Object.fromEntries(fields.map(([k, , t]) => [k, t === "yes" ? true : t === "list" ? [] : t === "team" ? {} : t === "number" ? 0 : ""])) };
  const list = editing === `${kind}/${next}` ? [...rows, blank] : rows;
  return <div className="scroll"><table className="rows edit"><thead><tr>{fields.map(([k, label]) => <th key={k}>{label}</th>)}{can && <th><span className="sr">Edit</span></th>}</tr></thead>
    <tbody>{list.map((row) => { const key = `${kind}/${row.id ?? kind}`; return editing === key
      ? <EditRow key={key} path={key} row={row} fields={fields} canDelete={Boolean(prefix) && row !== blank} close={(changed) => { setEditing(""); if (changed) reload(); }} />
      : <tr key={key}>{fields.map(([k, , type]) => <td key={k}>{show(row[k], type)}</td>)}{can && <td><button className="link" onClick={() => setEditing(key)}>Edit<span className="sr"> {row.name}</span></button></td>}</tr>; })}</tbody></table>
    {can && prefix && <button onClick={() => setEditing(`${kind}/${next}`)}>Add</button>}</div>;
}

function EditRow({ path, row, fields, canDelete, close }: { path: string; row: any; fields: Field[]; canDelete: boolean; close: (changed: boolean) => void }) {
  const [draft, setDraft] = useState<Record<string, any>>(Object.fromEntries(fields.map(([k, , t]) => [k, t === "yes" ? row[k] : t === "number" ? String(row[k]) : show(row[k], t)])));
  const { busy, error, run } = useAction();
  const save = () => run(async () => {
    const values = Object.fromEntries(fields.map(([k, , t]) => [k, t === "yes" ? draft[k] : read(draft[k], t)]));
    await api(`/company/${path}`, "PUT", { ...row, ...values });
    close(true);
  });
  return <tr className="editing">{fields.map(([k, label, type]) => <td key={k}>{type === "yes"
    ? <input type="checkbox" aria-label={label} checked={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.checked })} />
    : <input type={type === "number" || type === "date" ? type : "text"} step="any" aria-label={label} value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />}</td>)}
    <td><button className="main" disabled={busy} onClick={save}>Save</button> <button className="link" onClick={() => close(false)}>Cancel</button>
      {canDelete && <button className="link" disabled={busy} onClick={() => confirm(`Delete ${row.name}?`) && run(async () => { await api(`/company/${path}`, "DELETE"); close(true); })}>Delete</button>}<Problem text={error} /></td></tr>;
}
