/** Business words for the codes the server uses. */
import { getLang, list, pct, sar, t, tx } from "./i18n";

export const decision = (id: string) => ({
  bid: t("Bid"), bid_with_partner: t("Bid with a partner"), revise_price: t("Raise the price"), no_bid: t("Don't bid"), need_info: t("Ask for more information"),
})[id] ?? id;

/** One sentence that says what the decision means. */
export const meaning = (id: string) => ({
  bid: t("We meet every requirement and the profit is good enough."),
  bid_with_partner: t("We can do this work if a partner covers what we lack."),
  revise_price: t("We can do this work, but not at this price."),
  no_bid: t("This tender is not right for us. Spend the time elsewhere."),
  need_info: t("The tender says too little to decide. Ask the agency first."),
})[id] ?? "";

/** The manager agrees with the advice. The advice itself can be "don't bid" or "ask first". */
export function outcome(run: { status: string; decision?: string | null }) {
  if (run.status !== "approved") return run.status;
  return run.decision === "no_bid" ? "rejected" : run.decision === "need_info" ? "questions" : "approved";
}

export const status = (id: string, advice?: string | null) => id === "approved" && advice === "no_bid" ? t("Agreed not to bid") : id === "approved" && advice === "need_info" ? t("Questions approved") : ({
  running: t("Analyzing now"), interrupted: t("Interrupted"), failed: t("Stopped"), draft: t("Ready to send"),
  pending: t("Waiting for the manager"), approved: t("Approved"), rejected: t("Rejected"),
})[id] ?? id;

export const answer = (id: string) => ({ met: t("Ready"), met_by_partner: t("Covered by a partner"), not_met: t("Missing"), unclear: t("Unclear") })[id] ?? id;

const SECTORS: Record<string, string> = {
  it_software: "IT and software", consulting_professional: "Consulting", vehicles_spare_parts: "Vehicles and spare parts", building_materials_electrical: "Building materials",
  construction_works: "Construction", equipment_machinery: "Equipment", furniture_consumer_goods: "Furniture and goods", media_events: "Media and events",
  energy_chemicals: "Energy and chemicals", finance_insurance_property: "Finance and property", agriculture_environment: "Agriculture and environment",
  education_training: "Education and training", food_catering: "Food and catering", logistics_transport: "Transport", maintenance_operation: "Maintenance",
  medical: "Medical", security_safety: "Security and safety", telecom: "Telecom", other: "Other",
};
export const sector = (id: string) => tx(SECTORS[id] ?? id);

export const law = (regime: string) => regime === "2019" ? t("2019 procurement law (Royal Decree M/128)") : t("2026 procurement law (Royal Decree M/76)");

/** "2019 Regulations, article 118" in the reader's language. */
export const article = (source: string) => { const [name, number] = source.split(", article "); return number ? `${tx(name)} · ${t("Article {n}", { n: number })}` : source; };

/** How well a title matches our sector. This is never the chance of winning. */
export const match = (fit: number, good: number) => fit >= good ? "good" : fit >= good / 2 ? "some" : "low";
export const matchName = (level: string) => ({ good: t("Matches our work"), some: t("Partly matches"), low: t("Different work") })[level] ?? level;

/** The public list is Arabic. A few demo tenders also have an English name. */
type Named = { title: string; agency: string; title_en?: string | null; agency_en?: string | null };
export const titleOf = (x: Named) => (getLang() === "en" && x.title_en) || x.title;
export const agencyOf = (x: Named) => (getLang() === "en" && x.agency_en) || x.agency.replace(/^\d{6,}/, "");  // some public names start with a stray date

/** What a what-if version changed, in one line. */
export function changes(c: any, partners: Record<string, string> = {}): string {
  return list([
    ...Object.entries<number>(c.unavailable_people).filter(([, n]) => n > 0).map(([job, n]) => t("{job}: {n} fewer", { job: tx(job), n })),
    ...(c.cost_increase_pct ? [t("Costs changed by {n}", { n: pct(c.cost_increase_pct) })] : []),
    ...c.removed_certifications.map((name: string) => t("Without {name}", { name: tx(name) })),
    ...c.unavailable_partners.map((id: string) => t("{name} can't join", { name: partners[id] ?? id })),
    ...(c.extra_requirement ? [t("New requirement: {text}", { text: c.extra_requirement })] : []),
  ]) || t("Our real company data");
}

const money = (text: string) => sar(Number(text.replace(/,/g, "")));
const WAYS: [RegExp, (...found: string[]) => string][] = [
  [/^Agree terms with (.+)\.$/, (name) => t("Agree terms with {name}.", { name })],
  [/^Can you explain requirement (\w+)\?$/, (name) => t("Can you explain requirement {name}?", { name })],
  [/^Bid with (.+)\.$/, (name) => t("Bid with {name}.", { name })],
  [/^We can't meet (.+), and it is mandatory\.$/, (names) => t("We can't meet {names}, and it is mandatory.", { names: list(names.split(" and ")) })],
  [/^Raise the price to at least SAR ([\d,]+), or don't bid\.$/, (price) => t("Raise the price to at least {price}, or don't bid.", { price: money(price) })],
  [/^The expected margin is (-?[\d.]+)%, and our minimum is ([\d.]+)%\.$/, (margin, minimum) => t("The expected margin is {margin}, and our minimum is {minimum}.", { margin: pct(Number(margin)), minimum: pct(Number(minimum)) })],
];
/** Sentences the agent wrote. The fixed ones have a translation. Others stay as written. */
export function agentText(text: string) {
  for (const [pattern, say] of WAYS) { const found = text.match(pattern); if (found) return say(...found.slice(1)); }
  return tx(text);
}
/** The same for a text with more than one sentence. */
export const agentSays = (text: string) => text.split(/(?<=\.) +/).map(agentText).join(" ");
/** Values in the table that compares two versions. */
export const compared = (text: string) => /^SAR -?[\d,]+$/.test(text) ? money(text.slice(4)) : /^-?[\d.]+%$/.test(text) ? pct(Number(text.slice(0, -1))) : tx(text);
