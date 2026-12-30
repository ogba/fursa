import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useData } from "../api";
import { day, num, t, type Text } from "../i18n";
import type { App } from "../main";
import { Agency, Badge, Empty, Loading, Problem, Source, Status, TenderName, Tip, Title } from "../ui";
import * as words from "../words";

const VIEWS: [string, Text][] = [["match", "Matches our work"], ["documents", "Has documents"], ["hidden", "Matches us, filed elsewhere"], ["evaluated", "Already evaluated"], ["all", "All tenders"]];

export default function Explore({ start, app }: { start: string; app: App }) {
  const asked = new URLSearchParams(start);  // "?all", or everything after a search, so Back returns to the same list
  const first = asked.get("view") ?? start;
  const [typed, setTyped] = useState(asked.get("q") ?? "");
  const [q, setQ] = useState(typed);
  const [field, setField] = useState(asked.get("sector") ?? "");
  const [view, setView] = useState(VIEWS.some(([v]) => v === first) ? first : "match");
  const [sort, setSort] = useState(asked.get("sort") ?? "newest");
  const [page, setPage] = useState(Math.max(1, Number(asked.get("page")) || 1));
  useEffect(() => history.replaceState(null, "", `#/tenders?${new URLSearchParams({ view, q, sector: field, sort, page: String(page) })}`), [view, q, field, sort, page]);
  const turn = (to: number) => { setPage(to); scrollTo(0, 0); };
  const params = new URLSearchParams({ q, sector: field, sort, page: String(page), ...(view !== "all" && { [view]: "true" }) });
  const { data, error } = useData(`/tenders?${params}`);
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / 20));
  const change = (set: (v: string) => void) => (value: string) => { set(value); setPage(1); };
  const about: Record<string, string> = {
    match: t("Tenders whose title looks like the work we do."), documents: t("Tenders with a requirements document, so Fursa can check everything."),
    hidden: t("The agency filed these under another sector, but they look like our work. A normal search misses them."),
    evaluated: t("Tenders that someone in the company has already analyzed."), all: t("Every tender in the public list."),
  };

  return <>
    <Title note={<>{t("Public listings from Etimad, the government tender portal.")} <Source of="real" /></>}>{t("Explore tenders")}</Title>
    <div className="chips" role="group" aria-label={t("Show")}>{VIEWS.map(([key, name]) => <button key={key} aria-pressed={view === key} onClick={() => change(setView)(key)}>{t(name)}</button>)}</div>
    <p className="quiet">{about[view]}</p>
    <form className="filters" onSubmit={(e) => { e.preventDefault(); change(setQ)(typed); }}>
      <label className="grow">{t("Search")}<span className="searchbox"><Search size={16} aria-hidden /><input type="search" value={typed} dir="auto" placeholder={t("Title, agency or number")} onChange={(e) => { setTyped(e.target.value); if (!e.target.value) change(setQ)(""); }} /></span></label>
      <label>{t("Sector")}<select value={field} onChange={(e) => change(setField)(e.target.value)}>
        <option value="">{t("All sectors")}</option>{data?.sectors.map((s: string) => <option key={s} value={s}>{words.sector(s)}</option>)}</select></label>
      <label>{t("Sort by")}<select value={sort} onChange={(e) => change(setSort)(e.target.value)}>
        <option value="newest">{t("Newest first")}</option><option value="oldest">{t("Oldest first")}</option><option value="match">{t("Best match first")}</option></select></label>
      <button>{t("Search")}</button>
    </form>
    <Problem text={error} />
    {!data ? <Loading /> : !data.total ? <Empty title={t("No tender matches")}><p>{t("Try fewer words or another filter. The titles are in Arabic, so Arabic words work best.")}</p>
      <button onClick={() => { setTyped(""); setQ(""); setField(""); change(setView)("all"); }}>{t("Show all tenders")}</button></Empty> : <>
      <table className="rows tenders"><thead><tr><th>{t("Tender")}</th><th>{t("Sector")}</th>
        <th>{t("Match")} <Tip label={t("What does match mean?")}>{t("How closely the title looks like the work we do. It is not the chance of winning.")}</Tip></th><th>{t("Published")}</th><th>{t("Evaluation")}</th><th><span className="sr">{t("Open")}</span></th></tr></thead>
        <tbody>{data.tenders.map((x: any) => { const level = words.match(x.fit, app.goodFit); return <tr key={x.ref}>
          <td data-label={t("Tender")}><a className="strong" href={`#/tenders/${x.ref}`}><TenderName of={x} /></a><small><Agency of={x} /></small></td>
          <td data-label={t("Sector")}>{words.sector(x.sector)}</td>
          <td data-label={t("Match")}><Badge state={level === "good" ? "done" : level === "some" ? "attention" : "skipped"}>{words.matchName(level)}</Badge></td>
          <td data-label={t("Published")} className="nowrap">{day(x.published)}</td>
          <td data-label={t("Evaluation")}>{x.latest ? <Status is={x.latest.status} advice={x.latest.decision} /> : <span className="quiet">{x.has_documents ? t("Ready to analyze") : t("Not analyzed yet")}</span>}</td>
          <td><a className="button small" href={`#/tenders/${x.ref}`}>{x.latest ? t("Open") : t("View")}<span className="sr"> {x.ref}</span></a></td></tr>; })}</tbody></table>
      <div className="pager"><button disabled={page < 2} onClick={() => turn(page - 1)}>{t("Previous")}</button><span>{t("Page {n} of {all}. Tenders: {total}.", { n: num(page), all: num(pages), total: num(data.total) })}</span>
        <button disabled={page >= pages} onClick={() => turn(page + 1)}>{t("Next")}</button></div>
      <p className="quiet">{t("The public list does not give closing dates. Check them on Etimad.")}</p>
    </>}
  </>;
}
