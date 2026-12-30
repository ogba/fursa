/** Business words for the codes the server uses. */
import { getLang, t, tx } from "./i18n";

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

export const status = (id: string) => ({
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
export const agencyOf = (x: Named) => (getLang() === "en" && x.agency_en) || x.agency;

const WAYS: [RegExp, (name: string) => string][] = [
  [/^Agree terms with (.+)\.$/, (name) => t("Agree terms with {name}.", { name })],
  [/^Can you explain requirement (\w+)\?$/, (name) => t("Can you explain requirement {name}?", { name })],
];
/** Sentences the agent wrote. The fixed ones have a translation. Others stay as written. */
export function agentText(text: string) {
  for (const [pattern, say] of WAYS) { const found = text.match(pattern); if (found) return say(found[1]); }
  return tx(text);
}
