export const DECISIONS: Record<string, string> = {
  bid: "Bid", bid_with_partner: "Bid with a partner", revise_price: "Revise the price", no_bid: "Don't bid", need_info: "Ask for more information",
};
export const STATUSES: Record<string, string> = {
  running: "Working", interrupted: "Interrupted", failed: "Stopped", draft: "Ready to review", pending: "Waiting for approval", approved: "Approved", rejected: "Rejected",
};
export const ANSWERS: Record<string, string> = { met: "Met", met_by_partner: "Met by partner", not_met: "Not met", unclear: "Unclear" };
export const TOOLS: Record<string, string> = {
  read_tender: "Read the tender", predict_fit: "Ran the prediction model", search_regulations: "Searched the law", check_certifications: "Checked certificates",
  check_team: "Checked the team", check_experience: "Checked past projects", find_partners: "Looked for a partner",
  calculate_finances: "Calculated the money", compare_delivery_options: "Compared ways to deliver", submit_recommendation: "Handed in the recommendation",
};
const SECTORS: Record<string, string> = {
  it_software: "IT and software", consulting_professional: "Consulting", vehicles_spare_parts: "Vehicles and spare parts", building_materials_electrical: "Building materials",
  equipment_machinery: "Equipment", furniture_consumer_goods: "Furniture and goods", media_events: "Media and events", energy_chemicals: "Energy and chemicals",
  finance_insurance_property: "Finance and property", agriculture_environment: "Agriculture and environment",
};
export const sector = (id: string) => SECTORS[id] ?? (id.charAt(0).toUpperCase() + id.slice(1)).replaceAll("_", " ");
export const sar = (n: number) => `SAR ${Math.round(n).toLocaleString("en")}`;
export const percent = (n: number) => `${Math.round(n * 100)}%`;
export const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const time = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** One line that says what a tool found. */
export function found(tool: string, r: any): string {
  if (r.error) return r.error;
  switch (tool) {
    case "read_tender": return `${r.requirement_ids.length || "No"} numbered requirements. The ${r.law.applies} applies.`;
    case "predict_fit": return `${percent(r.fit_with_our_sectors)} likely to be in our field.`;
    case "search_regulations": return r.articles.map((a: any) => a.source).slice(0, 3).join(" · ");
    case "check_certifications": return r.certificates.map((c: any) => `${c.certificate}: ${c.valid ? "valid" : c.held ? "expired" : "missing"}`).join(" · ");
    case "check_team": return r.roles.map((x: any) => `${x.role}: ${x.free} free, ${x.needed} needed`).join(" · ");
    case "check_experience": return `Finished projects: ${r.projects.length}. Needed: ${r.needed}.`;
    case "find_partners": return !r.partners.length ? "No partner has this." : r.partners.map((p: any) =>
      `${p.name}: ${p.usable ? "can do it" : !r.partner_allowed_for_this_requirement ? "has it, but the bidder must hold it" : !p.within_legal_limit ? `wants ${p.share_pct}%, the limit is ${r.legal_limit_pct}%` : "not available"}`).join(" · ");
    case "calculate_finances": return `Margin ${r.margin_pct}%. Our minimum is ${r.minimum_margin_pct}%.`;
    case "compare_delivery_options": return r.options.map((o: any) => `${o.delivery_name}: ${o.margin_pct}%`).join(" · ");
    default: return "";
  }
}
