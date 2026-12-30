import { FiveSteps } from "../Intro";
import { t, type Text } from "../i18n";
import type { App } from "../main";
import { Title } from "../ui";

const WORDS: [Text, Text][] = [
  ["Tender", "A public request from a government agency for companies to offer work and a price."],
  ["Etimad", "The Saudi government portal where agencies publish tenders and companies send bids."],
  ["Mandatory requirement", "Something the bidder must have. Missing one can rule out the bid."],
  ["Match", "How closely a tender's title looks like the work we do. It is not the chance of winning."],
  ["Profit margin", "The part of the contract value that is left after all costs."],
  ["Partner", "Another company that does part of the work for us. The law limits its share."],
  ["Bank guarantee", "Money a bank promises to the agency if we don't deliver."],
  ["Evidence", "The facts behind the recommendation: our records, the law and the calculation."],
];

export default function Help({ app }: { app: App }) {
  return <>
    <Title note={t("Fursa helps you find the right government tenders and decide whether to bid.")} side={<button onClick={app.showIntro}>{t("Show the welcome message")}</button>}>{t("How it works")}</Title>
    <section className="card"><FiveSteps /><a className="button main" href="#/demo">{t("Try a guided example")}</a></section>
    <div className="pair">
      <section className="card"><h2>{t("Who does what")}</h2>
        <h3>{t("Fursa")}</h3><p>{t("It reads, checks and explains. Fixed rules compare its recommendation with the evidence before you see it.")}</p>
        <h3>{t("Analyst")}</h3><p>{t("Chooses a tender, starts the analysis, and sends the recommendation to the manager.")}</p>
        <h3>{t("Manager")}</h3><p>{t("Approves, rejects, or asks for more investigation.")}</p>
        <h3>{t("What Fursa never does")}</h3><p>{t("It never sends a bid to Etimad, and it never decides for you.")}</p></section>
      <section className="card"><h2>{t("Words we use")}</h2><dl className="glossary">{WORDS.map(([word, text]) => <div key={word}><dt>{t(word)}</dt><dd>{t(text)}</dd></div>)}</dl></section>
    </div>
  </>;
}
