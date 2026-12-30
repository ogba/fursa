/** Plain words for the agent's tools, steps and answers. */
import { both, list, pct, sar, t, tx } from "./i18n";
import type { Decision, RunStatus } from "./api";

export const decision = (d: Decision) =>
  ({
    bid: t("Bid"),
    bid_with_partner: t("Bid with a partner"),
    raise_price: t("Bid only at a higher price"),
    no_bid: t("Don't bid"),
    ask_first: t("Ask questions first"),
  })[d];

export const status = (s: RunStatus) =>
  ({
    running: t("Working"),
    stopped: t("Stopped"),
    waiting: t("Waiting for you"),
    approved: t("You agreed"),
    rejected: t("You disagreed"),
  })[s];

export const answer = (s: string) =>
  ({
    met: t("We meet it"),
    met_by_partner: t("A partner covers it"),
    not_met: t("We don't meet it"),
    unclear: t("Not clear"),
  })[s] ?? s;

/** What agreeing means depends on the advice. */
export const agree = (d: Decision, price?: number) =>
  ({
    bid: t("Agree: we bid"),
    bid_with_partner: t("Agree: we bid with this partner"),
    raise_price: t("Agree: we bid at {price} or more", { price: sar(price ?? 0) }),
    no_bid: t("Agree: we don't bid"),
    ask_first: t("Agree: we send the questions"),
  })[d];

export const tool = (name: string) =>
  (
    ({
      read_tender: t("Read the tender"),
      note_requirements: t("List the requirements"),
      search_rules: t("Search the rules"),
      check_certificates: t("Check our certificates"),
      check_team: t("Check our people"),
      check_projects: t("Check our past projects"),
      find_partner: t("Look for a partner"),
      calculate_profit: t("Calculate the profit"),
      compare_ways_to_deliver: t("Compare ways to do the work"),
      predict_win_chance: t("Predict the chance to win"),
      submit_answer: t("Hand in the answer"),
    }) as Record<string, string>
  )[name] ?? name;

/** The names of what the agent sends to a tool. */
export const inputName = (name: string) =>
  (
    ({
      requirement_id: t("Requirement"),
      certificates: t("Certificates"),
      people: t("People"),
      team: t("Team"),
      field: t("Field"),
      projects_needed: t("Projects needed"),
      query: t("Question"),
      partner_id: t("Partner"),
      contract_value: t("Contract value"),
      other_costs: t("Other costs"),
      margin_pct: t("Margin"),
      with_partner: t("With a partner"),
      delivery_option: t("Way to work"),
      quotes: t("Requirements"),
      passages: t("Requirements"),
    }) as Record<string, string>
  )[name] ?? name;

/** What one tool found, in one line. "ok" is false when it is bad news. */
export function found(name: string, r: any): { text: string; ok: boolean } {
  if (r.error) return { text: tx(r.error), ok: false };
  switch (name) {
    case "read_tender": {
      const count = (r.requirements ?? r.requirement_ids).length; // older runs only saved the ids
      return {
        text: count
          ? t("Mandatory requirements in the document: {n}", { n: count })
          : t("The requirements are not numbered, so the agent looks for them"),
        ok: true,
      };
    }
    case "note_requirements":
      return {
        text: t("Found {n} requirements. Each one is really in the document.", { n: r.requirements.length }),
        ok: true,
      };
    case "search_rules":
      return {
        text: t("Found: {rules}", {
          rules: list(r.rules.map((x: any) => both(x, "title"))),
        }),
        ok: true,
      };
    case "check_certificates":
      return r.met
        ? {
            text: t("All valid: {names}", { names: list(r.certificates.map((c: any) => tx(c.certificate))) }),
            ok: true,
          }
        : {
            text: t("Missing: {names}", {
              names: list(r.certificates.filter((c: any) => !c.valid).map((c: any) => tx(c.certificate))),
            }),
            ok: false,
          };
    case "check_team":
      return {
        text: r.roles
          .map((x: any) =>
            t("{role}: {free} free, {needed} needed", { role: tx(x.role), free: x.free, needed: x.needed }),
          )
          .join(" · "),
        ok: r.met,
      };
    case "check_projects":
      return {
        text: t("Finished projects: {n}. Needed: {needed}", { n: r.projects.length, needed: r.needed }),
        ok: r.met,
      };
    case "find_partner": {
      const usable = r.partners.filter((p: any) => p.usable);
      if (r.bidder_must_hold_it)
        return { text: t("The bidder must meet this itself. No partner may cover it."), ok: false };
      return usable.length
        ? {
            text: t("{name} can cover it, for {share} of the contract", {
              name: list(usable.map((p: any) => p.name)),
              share: pct(usable[0].share_pct),
            }),
            ok: true,
          }
        : { text: t("No partner can cover it"), ok: false };
    }
    case "calculate_profit":
      return {
        text: t("Margin {margin}. Our minimum is {minimum}.", {
          margin: pct(r.margin_pct),
          minimum: pct(r.minimum_margin_pct),
        }),
        ok: r.good_enough,
      };
    case "compare_ways_to_deliver": {
      const best = r.ways.reduce((a: any, b: any) => (b.margin_pct > a.margin_pct ? b : a));
      return {
        text: t("The best way: {way}, margin {margin}", { way: tx(best.delivery_name), margin: pct(best.margin_pct) }),
        ok: best.good_enough,
      };
    }
    case "predict_win_chance":
      return { text: t("Chance to win: {chance}", { chance: pct(r.win_chance_pct) }), ok: true };
  }
  return { text: "", ok: true };
}

/** The main reason in one short sentence. It comes from the facts, not from the AI model. */
export function reason(r: any): string {
  const unmet = r.requirements.filter((x: any) => x.status === "not_met").map((x: any) => x.id);
  switch (r.decision as Decision) {
    case "bid":
      return t("We meet every requirement, and the work earns enough.");
    case "bid_with_partner":
      return t("{name} covers what we lack, and the work earns enough.", { name: r.partner?.name ?? "" });
    case "raise_price":
      return t("We have the skills, but the profit is too low.");
    case "ask_first":
      return t("The document leaves important questions open.");
    case "no_bid":
      if (unmet.length) return t("We don't meet {ids}, and it is mandatory.", { ids: list(unmet) });
      return r.cost?.profit < 0
        ? t("We would lose money at this price.")
        : t("The work earns too little at this price.");
  }
}

/** One line for each sentence, so a long summary is easy to read. "SAR 2.2 million" stays in one piece. */
export const sentences = (text: string) => text.split(/(?<=[.!?؟])\s+(?=[A-Z\u0600-\u06FF])/);
