/** The story of one analysis, for a business reader. Each slide answers one question.
 *
 *  It only reads the saved events of the run. It never starts the agent, and it never fills a gap:
 *  a question that the agent did not check has no slide. */
import type { Run, Step, Tender } from "./api";
import { pct, t, tx } from "./i18n";
import * as words from "./words";

export type Topic = "tender" | "certificates" | "people" | "projects" | "partner" | "profit" | "chance" | "advice";
export type Tone = "good" | "bad" | "warn" | "calm";
export type Slide = {
  topic: Topic;
  name: string;
  question: string;
  figure: string; // the answer in one number or word
  headline: string; // the answer in one sentence
  tone: Tone;
  covered?: boolean; // we lack something, but a partner has it
  facts: any;
};
type Check = { about: string; facts: any; covered: boolean };

const sum = (numbers: number[]) => numbers.reduce((a, b) => a + b, 0);
const unique = (items: any[], key: string) => [...new Map(items.map((item) => [item[key], item])).values()];

export function buildSlides(events: Step[], run: Run, tender: Tender): Slide[] {
  const found = events
    .filter((e) => e.kind === "tool_result" && !e.result.error)
    .map((e) => ({
      tool: e.tool as string,
      about: (events.find((c) => c.kind === "tool_call" && c.call === e.call)?.args.requirement_id ?? "") as string,
      facts: e.result,
    }));
  const last = (tool: string) => found.findLast((f) => f.tool === tool)?.facts;
  const result = run.status === "running" ? null : run.result;

  const searches = found.filter((f) => f.tool === "find_partner");
  const helped = searches.filter((f) => f.facts.partners.some((p: any) => p.usable)).map((f) => f.about);

  /** The last check of each requirement. If a partner covers it, we keep the check that shows our own gap. */
  function checksOf(tool: string): Check[] {
    const checks = new Map<string, Check>();
    for (const { about, facts } of found.filter((f) => f.tool === tool)) {
      const covered = helped.includes(about),
        before = checks.get(about);
      if (covered && facts.met && before && !before.facts.met) continue;
      checks.set(about, { about, facts, covered });
    }
    return [...checks.values()];
  }
  const slides: Slide[] = [];

  const read = last("note_requirements") ?? last("read_tender");
  if (read) {
    const needs: Tender["requirements"] =
      result?.needs ?? last("note_requirements")?.requirements ?? tender.requirements;
    slides.push({
      topic: "tender",
      name: t("The tender"),
      question: t("What do they ask for?"),
      figure: String(needs.length),
      headline: needs.length
        ? t("Every one of these is mandatory.")
        : t("The agent found no clear requirements in the document."),
      tone: needs.length ? "calm" : "warn",
      facts: { needs, tender },
    });
  }

  const papers = checksOf("check_certificates");
  if (papers.length) {
    const all = unique(
      papers.flatMap((c) => c.facts.certificates.map((x: any) => ({ ...x, covered: c.covered }))),
      "certificate",
    );
    const missing = all.filter((x) => !x.valid);
    slides.push({
      topic: "certificates",
      name: t("Certificates"),
      question: t("Do we have the certificates?"),
      figure: t("{n} of {all}", { n: all.length - missing.length, all: all.length }),
      headline: !missing.length
        ? t("We have every certificate they ask for.")
        : missing.length === 1
          ? t("We don't have {name}.", { name: tx(missing[0].certificate) })
          : t("We are missing {n} certificates.", { n: missing.length }),
      tone: missing.length ? "bad" : "good",
      covered: missing.length > 0 && missing.every((x) => x.covered),
      facts: all,
    });
  }

  const teams = checksOf("check_team");
  if (teams.length) {
    const roles = unique(
      teams.flatMap((c) => c.facts.roles.map((x: any) => ({ ...x, covered: c.covered }))),
      "role",
    );
    const short = roles.filter((x) => x.free < x.needed),
      gap = sum(short.map((x) => x.needed - x.free)),
      needed = sum(roles.map((x) => x.needed));
    slides.push({
      topic: "people",
      name: t("People"),
      question: t("Do we have the people?"),
      figure: t("{n} of {all}", { n: needed - gap, all: needed }),
      headline: !gap
        ? t("Everyone we need is free.")
        : gap === 1
          ? t("We are missing 1 {role}.", { role: tx(short[0].role) })
          : t("We are missing {n} people.", { n: gap }),
      tone: gap ? "bad" : "good",
      covered: gap > 0 && short.every((x) => x.covered),
      facts: roles,
    });
  }

  const works = checksOf("check_projects");
  if (works.length) {
    const projects = unique(
        works.flatMap((c) => c.facts.projects),
        "name",
      ),
      open = works.filter((c) => !c.facts.met);
    slides.push({
      topic: "projects",
      name: t("Experience"),
      question: t("Have we done this before?"),
      figure: String(projects.length),
      headline: open.length
        ? t("We have not finished enough similar projects.")
        : t("We have finished similar projects."),
      tone: open.length ? "bad" : "good",
      covered: open.length > 0 && open.every((c) => c.covered),
      facts: projects,
    });
  }

  if (searches.length) {
    const partners = unique(
      searches.flatMap((f) =>
        f.facts.partners.map((p: any) => ({ ...p, bidder_must_hold_it: f.facts.bidder_must_hold_it })),
      ),
      "name",
    );
    const best = result?.partner ?? partners.find((p) => p.usable);
    slides.push({
      topic: "partner",
      name: t("Partner"),
      question: t("Can a partner fill the gap?"),
      figure: best ? t("Yes") : t("No"),
      headline: best
        ? t("{name} can help, for {share} of the contract.", { name: best.name, share: pct(best.share_pct) })
        : searches.some((f) => f.facts.bidder_must_hold_it)
          ? t("The bidder must meet this itself. No partner may cover it.")
          : t("No partner can cover it"),
      tone: best ? "good" : "bad",
      facts: partners.map((p) => ({ ...p, chosen: p.name === best?.name })),
    });
  }

  const cost = result?.cost ?? last("calculate_profit");
  if (cost) {
    const ways = unique(last("compare_ways_to_deliver")?.ways ?? [], "delivery_option");
    slides.push({
      topic: "profit",
      name: t("Profit"),
      question: t("Is it profitable?"),
      figure: pct(cost.margin_pct),
      headline: cost.good_enough
        ? t("The margin is above our minimum of {n}.", { n: pct(cost.minimum_margin_pct) })
        : cost.profit < 0
          ? t("We would lose money at this price.")
          : t("The margin is below our minimum of {n}.", { n: pct(cost.minimum_margin_pct) }),
      tone: cost.good_enough ? "good" : "bad",
      facts: { cost, ways },
    });
  }

  const chance = last("predict_win_chance");
  if (chance)
    slides.push({
      topic: "chance",
      name: t("Chance to win"),
      question: t("Can we win?"),
      figure: pct(chance.win_chance_pct),
      headline: t("We would win about {n} of 100 bids like this one.", { n: Math.round(chance.win_chance_pct) }),
      tone: "calm",
      facts: chance,
    });

  if (result)
    slides.push({
      topic: "advice",
      name: t("The advice"),
      question: t("Should we bid?"),
      figure: words.decision(result.decision),
      headline: words.reason(result) ?? "",
      tone:
        ({ no_bid: "bad", raise_price: "warn", ask_first: "warn" } as Record<string, Tone>)[result.decision] ?? "good",
      facts: result,
    });
  return slides;
}
