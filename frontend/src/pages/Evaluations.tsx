import { useState } from "react";
import { useData } from "../api";
import { t, time } from "../i18n";
import { Agency, Empty, Loading, Problem, Status, TenderName, Title, Verdict } from "../ui";
import * as words from "../words";
import { link } from "./Overview";

const GROUPS: Record<string, string[]> = { all: [], open: ["running", "draft", "failed", "interrupted"], pending: ["pending"], approved: ["approved"], rejected: ["rejected"] };

export default function Evaluations() {
  const asked = location.hash.split("?")[1] ?? "";
  const [group, setGroup] = useState(asked in GROUPS ? asked : "all");
  const { data, error } = useData<any[]>("/assessments");
  if (!data) return error ? <Problem text={error} /> : <Loading />;
  const names: Record<string, string> = { all: t("All"), open: t("In progress"), pending: words.status("pending"), approved: words.status("approved"), rejected: words.status("rejected") };
  const inGroup = (key: string) => data.filter((r) => !GROUPS[key].length || GROUPS[key].includes(r.status));
  const rows = inGroup(group);
  return <>
    <Title note={t("Every analysis is kept, with the data it was based on.")}>{t("My evaluations")}</Title>
    <div className="chips" role="group" aria-label={t("Show")}>{Object.keys(GROUPS).map((key) => <button key={key} aria-pressed={group === key} onClick={() => setGroup(key)}>{names[key]} ({inGroup(key).length})</button>)}</div>
    {!rows.length ? <Empty title={t("Nothing here")}><p>{t("Choose a tender and press “Analyze this tender”.")}</p><a className="button main" href="#/tenders">{t("Explore tenders")}</a></Empty>
      : <table className="rows"><thead><tr><th>{t("Tender")}</th><th>{t("Recommendation")}</th><th>{t("Status")}</th><th>{t("Started")}</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}>
          <td data-label={t("Tender")}><a className="strong" href={link(r)}><TenderName of={r} /></a><small><Agency of={r} /> · {t("Version {n}", { n: r.version })}{r.changed && ` · ${t("with changes")}`}{r.sample && ` · ${t("sample")}`}</small></td>
          <td data-label={t("Recommendation")}><Verdict is={r.decision} /></td><td data-label={t("Status")}><Status is={r.status} /></td><td data-label={t("Started")} className="nowrap">{time(r.created_at)}</td></tr>)}</tbody></table>}
  </>;
}
