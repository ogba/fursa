/** Plain words for the agent's tools, steps and answers. */
import { list, pct, sar, t, tx } from "./i18n";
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
          rules: list(r.rules.map((x: any) => (document.documentElement.lang === "ar" && x.title_ar) || x.title)),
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

/** The main reason, written from the numbers. A model writes its own summary, so we show that one as it is. */
export function summary(run: { mode: string; result: any }, unmet: string[]): string {
  const r = run.result,
    c = r.cost;
  if (run.mode === "live") return r.summary;
  const margin = c
    ? t("The expected margin is {margin}, and our minimum is {minimum}.", {
        margin: pct(c.margin_pct),
        minimum: pct(c.minimum_margin_pct),
      })
    : "";
  if (r.decision === "bid") return `${t("We meet every requirement.")} ${margin}`;
  if (r.decision === "bid_with_partner")
    return `${t("{name} covers what we lack.", { name: r.partner?.name ?? "" })} ${margin}`;
  if (r.decision === "raise_price")
    return `${t("We have the skills, but the profit is too low.")} ${margin} ${t("The price must be at least {price}.", { price: sar(c?.lowest_good_price ?? 0) })}`;
  if (r.decision === "ask_first")
    return t("The document does not say enough. We can't check our ability or the cost yet.");
  return unmet.length
    ? t("We don't meet {ids}, and it is mandatory. No partner may cover it. The agency would exclude our offer.", {
        ids: list(unmet),
      })
    : `${t("No way of doing this work makes enough profit.")} ${margin}`;
}
