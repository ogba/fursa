import { useState } from "react";
import { useData } from "../api";
import { Arabic, Loading, open, Problem, Source, Title } from "../parts";
import { day, percent, sector } from "../words";

export default function Tenders() {
  const start = location.hash.split("?")[1];
  const [q, setQ] = useState("");
  const [typed, setTyped] = useState("");
  const [field, setField] = useState("");
  const [show, setShow] = useState(start ?? "all");
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ q, sector: field, page: String(page), match: String(show === "match"), hidden: String(show === "hidden") });
  const { data, error } = useData(`/tenders?${params}`);
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / 20));
  const change = (set: (v: string) => void) => (value: string) => { set(value); setPage(1); };

  return <>
    <Title note={<><Source of="real" /> Public listings from Etimad, the government tender portal.</>}>Tenders</Title>
    <form className="filters" onSubmit={(e) => { e.preventDefault(); change(setQ)(typed); }}>
      <label>Search<input type="search" value={typed} dir="auto" placeholder="Title, agency or number" onChange={(e) => { setTyped(e.target.value); if (!e.target.value) change(setQ)(""); }} /></label>
      <label>Sector chosen by the agency<select value={field} onChange={(e) => change(setField)(e.target.value)}>
        <option value="">All sectors</option>{data?.sectors.map((s: string) => <option key={s} value={s}>{sector(s)}</option>)}</select></label>
      <label>Show<select value={show} onChange={(e) => change(setShow)(e.target.value)}>
        <option value="all">All tenders</option><option value="match">Fits our company</option><option value="hidden">Fits us, but filed elsewhere</option></select></label>
      <button>Search</button>
    </form>
    <Problem text={error} />
    {!data ? <Loading /> : !data.total ? <p className="empty">No tender matches. Try fewer words, or choose “All tenders”.</p> : <>
      <table className="rows"><thead><tr><th>Tender</th><th>Agency chose</th><th>Model says</th><th>Fit</th><th>Published</th></tr></thead>
        <tbody>{data.tenders.map((t: any) => <tr key={t.ref} {...open(`/tenders/${t.ref}`)}>
          <td><a href={`#/tenders/${t.ref}`}><Arabic>{t.title}</Arabic></a><small><Arabic>{t.agency}</Arabic></small></td>
          <td>{sector(t.sector)}</td><td>{sector(Object.keys(t.predicted).sort((a, b) => t.predicted[b] - t.predicted[a])[0])}</td>
          <td>{percent(t.fit)}</td><td className="nowrap">{day(t.published)}</td></tr>)}</tbody></table>
      <p className="pager"><button disabled={page < 2} onClick={() => setPage(page - 1)}>Newer</button> Page {page} of {pages.toLocaleString("en")} · {data.total.toLocaleString("en")} tenders
        <button disabled={page >= pages} onClick={() => setPage(page + 1)}>Older</button></p>
    </>}
  </>;
}
