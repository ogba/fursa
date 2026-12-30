import { useState } from "react";
import { useData } from "../api";
import { t, time } from "../i18n";
import { Agency, Empty, Loading, Problem, Status, TenderName, Title, Verdict } from "../ui";
import * as words from "../words";
import { link, newestOnly } from "./Overview";

/** The manager can approve the advice "don't bid", so the groups use the outcome. What-if tests have their own group. */
const GROUPS: Record<string, string[]> = { all: [], open: ["running", "draft", "failed", "interrupted", "questions"], pending: ["pending"], approved: ["approved"], rejected: ["rejected"], tests: [] };

export default function Evaluations() {
  const asked = location.hash.split("?")[1] ?? "";
  const [group, setGroup] = useState(asked in GROUPS ? asked : "all");
  const { data, error } = useData<any[]>("/assessments");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const names: Record<string, string> = { all: t("All"), open: t("In progress"), pending: words.status("pending"), approved: t("Approved to bid"), rejected: t("Not bidding"), tests: t("What-if tests") };
  const newest = new Set(newestOnly(data.filter((r) => !r.changed)));  // an old draft is no longer "in progress"
  const inGroup = (key: string) => data.filter((r) => key === "all" || (key !== "open" || newest.has(r)) && (key === "tests" ? r.changed : !r.changed && GROUPS[key].includes(words.outcome(r))));
  const rows = inGroup(group);
  return <>
    <Title note={t("Every analysis is kept, with the data it was based on.")}>{t("My evaluations")}</Title>
    <div className="chips" role="group" aria-label={t("Show")}>{Object.keys(GROUPS).map((key) => <button key={key} aria-pressed={group === key} onClick={() => setGroup(key)}>{names[key]} ({inGroup(key).length})</button>)}</div>
    {!rows.length ? <Empty title={t("Nothing here")}><p>{t("Choose a tender and press “Analyze this tender”.")}</p><a className="button main" href="#/tenders">{t("Explore tenders")}</a></Empty>
      : <table className="rows"><thead><tr><th>{t("Tender")}</th><th>{t("Recommendation")}</th><th>{t("Status")}</th><th>{t("Started")}</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}>
          <td data-label={t("Tender")}><a className="strong" href={link(r)}><TenderName of={r} /></a><small><Agency of={r} /> · {t("Version {n}", { n: r.version })}{r.changed && ` · ${t("what-if test")}`}{r.sample && ` · ${t("sample")}`}</small></td>
          <td data-label={t("Recommendation")}><Verdict is={r.decision} /></td><td data-label={t("Status")}><Status is={r.status} advice={r.decision} /></td><td data-label={t("Started")} className="nowrap">{time(r.created_at)}</td></tr>)}</tbody></table>}
  </>;
}
