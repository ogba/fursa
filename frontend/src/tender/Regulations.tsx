import { ExternalLink, Quote } from "lucide-react";
import { day, pct, t, tx } from "../i18n";
import { Empty, Note, Own, StateIcon } from "../ui";
import * as words from "../words";
import type { View } from "./Workspace";

/** The papers of article 13 that the company profile records. */
const PAPERS = ["Commercial Registration", "Zakat Certificate", "GOSI Certificate", "Nitaqat Certificate"];
const today = new Date().toISOString().slice(0, 10);

export default function Regulations({ tender, run, round }: View) {
  const { facts, result } = round, law = run?.law ?? tender.law, published = run?.published ?? tender.published;
  const others = facts.articles.filter((a) => !result?.citations.some((c: any) => c.article_id === a.article_id));
  const limit = [...facts.partners.values()][0];
  return <>
    <section className="card"><h2>{t("Which law applies, and why")}</h2>
      <p className="big">{words.law(law)}</p>
      <p>{law === "2019" ? t("This tender was published on {date}. The new law starts on 2 January 2027. Tenders published before that day stay under the 2019 law (Royal Decree M/76, clause 3).", { date: day(published) })
        : t("This tender was published on {date}. The new law started on 2 January 2027, so it applies.", { date: day(published) })}</p></section>
    {!run ? <Empty title={t("Analyze the tender to see the articles that matter")} /> : !result ? <p className="quiet">{t("The articles appear here when the recommendation is ready.")}</p>
      : result.citations.map((c: any) => { const a = run.articles[c.article_id]; return <section key={c.article_id + c.quote} className="card article">
        <h2><Own>{tx(a.name)}</Own> · {t("Article {n}", { n: a.number })}</h2>
        <h3><Quote size={15} aria-hidden /> {t("The law's own words")}</h3><blockquote dir="auto" lang="ar">{c.quote}</blockquote>
        <p className="quiet">{t("Compared word for word with the official text.")} <a href={a.url} target="_blank" rel="noreferrer">{t("Open the official source")} <ExternalLink size={13} aria-hidden /></a></p>
        <h3>{t("Why it matters")}</h3><p dir="auto">{words.agentText(c.why)}</p>
        {c.article_id === "regulations-2019-13" && <><h3>{t("What it means for this tender")}</h3><p>{t("Every bidder must show these papers, and they must be valid when the offers are opened:")}</p>
          <ul className="why">{PAPERS.map((paper) => { const held = run.certifications.find((x: any) => x.name === paper), ok = held && held.valid_until >= today; return <li key={paper}><StateIcon state={ok ? "done" : "failed"} /><span>{tx(paper)}: {ok ? t("Valid until {date}", { date: day(held.valid_until) }) : held ? t("Expired on {date}", { date: day(held.valid_until) }) : t("We don't have it")}</span></li>; })}</ul>
          <p className="quiet">{t("Some bidders need more papers, such as a chamber of commerce membership. Our profile does not record them, so check them yourself.")}</p></>}
        {limit?.legal_basis.article_id === c.article_id && <><h3>{t("What it means for this tender")}</h3>
          <p>{law === "2019" ? t("One partner may do up to {limit} of the contract. The agency must approve the partner first.", { limit: pct(limit.legal_limit_pct) })
            : t("All partners together may do up to {limit} of the contract. The agency must approve them first.", { limit: pct(limit.legal_limit_pct) })}</p></>}
      </section>; })}
    {others.length > 0 && <section className="card"><h2>{t("Other articles we looked at")}</h2>{others.map((a) => <details key={a.article_id} className="paper"><summary><Own>{words.article(a.source)}</Own></summary>
      <blockquote dir="auto" lang="ar">{a.text}</blockquote>{a.english && <blockquote dir="ltr" lang="en">{a.english}</blockquote>}<a href={a.url} target="_blank" rel="noreferrer">{t("Open the official source")}</a></details>)}</section>}
    <Note>{t("Fursa helps you find the right article. It does not replace a lawyer. Ask your legal team before you sign.")}</Note>
  </>;
}
