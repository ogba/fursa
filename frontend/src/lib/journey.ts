/** Turns one tender and its analysis into the steps of the workflow picture.
 *
 *  Every state comes from the tender, the run's status or a real event. The agent picks
 *  its own order, so a step is "done" when its result exists, not when its turn has passed. */
import { day, list, num, own, pct, sar, t, tx } from "../i18n";
import * as words from "../words";
import { readFacts, splitRounds, type Check, type Event, type Facts } from "./facts";

export type State = "done" | "active" | "attention" | "failed" | "pending" | "waiting" | "blocked" | "skipped";
export type StepId = "tender" | "requirements" | "sector" | "certificates" | "people" | "projects" | "regulations" | "partner" | "finance" | "recommendation" | "manager" | "report";
export type Finding = { ok: boolean | null; text: string };
export type Step = {
  id: StepId; phase: number; title: string; state: State; line: string; what: string; why: string; findings: Finding[]; next: string;
  needs: StepId[]; tab?: string; optional?: boolean; again?: boolean; label?: string;
};
export type Round = { number: number; question: string; steps: Step[]; facts: Facts; result: any };
export type Subject = {
  title: string; agency: string; title_en?: string | null; agency_en?: string | null; published: string; law: string;
  requirements: { id: string; text: string }[]; documents: unknown[]; status?: string; result?: any; decisions?: any[];
};

const TOOL_STEP: Record<string, StepId> = {
  read_tender: "requirements", predict_fit: "sector", search_regulations: "regulations", check_certifications: "certificates", check_team: "people",
  check_experience: "projects", find_partners: "partner", calculate_finances: "finance", compare_delivery_options: "finance",
};

/** Most steps are named by their state. A clear "no" is still a finished step. */
export const stepLabel = (s: Step) => s.label ?? stateName(s.state);
export const stateName = (s: State) => ({
  done: t("Done"), active: t("In progress"), attention: t("Needs attention"), failed: t("Not passed"), pending: t("Not started"),
  waiting: t("Waiting for the manager"), blocked: t("Could not check"), skipped: t("Not needed"),
})[s];

/** What one check compared, in plain words. */
export function checkRows(check: Check): { need: string; have: string; ok: boolean }[] {
  if (check.tool === "check_team") return check.found.roles.map((r: any) => ({ need: `${r.needed} × ${tx(r.role)}`, have: t("{n} free", { n: r.free }), ok: !r.short_by }));
  if (check.tool === "check_certifications") return check.found.certificates.map((c: any) => ({
    need: tx(c.certificate), have: c.valid ? t("Valid until {date}", { date: day(c.valid_until) }) : c.held ? t("Expired on {date}", { date: day(c.valid_until) }) : t("We don't have it"), ok: c.valid,
  }));
  return [{
    need: t("Finished projects in {field}: {n}", { field: tx(check.asked.field), n: check.found.needed }),
    have: check.found.projects.length ? list(check.found.projects.map((p: any) => `${p.name} (${p.year})`)) : t("None"), ok: check.found.met,
  }];
}

/** Why a partner can or can't help with a requirement. */
export function partnerVerdict(p: any, search: any): string {
  if (p.usable) return t("Can cover this for {share} of the contract. The law allows up to {limit}.", { share: pct(p.share_pct), limit: pct(search.legal_limit_pct) });
  if (!search.partner_allowed_for_this_requirement) return t("Has this, but the tender says the bidder itself must have it.");
  if (!p.within_legal_limit) return t("Wants {share} of the contract. The law allows only {limit}.", { share: pct(p.share_pct), limit: pct(search.legal_limit_pct) });
  return t("Has this, but is not available now.");
}

export function buildRounds(subject: Subject, events: Event[], goodFit: number): Round[] {
  const rounds = splitRounds(events);
  return rounds.map((round, i) => {
    const last = i === rounds.length - 1;
    const facts = readFacts(rounds.slice(0, i + 1).flatMap((r) => r.events));  // earlier evidence still counts
    const own = readFacts(round.events);
    const finished = !last || ["draft", "pending", "approved", "rejected"].includes(subject.status ?? "");
    const result = finished ? own.recommendation ?? (last ? subject.result : undefined) : undefined;
    const steps = buildSteps({ ...subject, status: last ? subject.status : "investigated", result }, facts, own.current, goodFit);
    const again = new Set(own.used.map((tool) => TOOL_STEP[tool]));
    return { number: i + 1, question: round.question, facts, result, steps: steps.map((s) => ({ ...s, again: i > 0 && again.has(s.id) })) };
  });
}

function buildSteps(s: Subject, facts: Facts, current: string[], goodFit: number): Step[] {
  const { result, status } = s;
  const running = status === "running", stopped = status === "failed" || status === "interrupted", finished = Boolean(result);
  const activeSteps = new Set(running ? current.map((tool) => TOOL_STEP[tool]) : []);
  const answers = new Map<string, any>((result?.requirements ?? []).map((a: any) => [a.id, a]));
  const hasNeeds = s.requirements.length > 0;

  const askFor = t("Add the tender document, or ask the agency the questions in the recommendation.");

  /** A step nobody used yet: still to come, or, at the end, not needed or impossible. */
  const unused = (blocked: string | false, skipped: string): { state: State; line: string; findings: Finding[] } =>
    finished ? (blocked ? { state: "blocked", line: blocked, findings: [] } : { state: "skipped", line: skipped, findings: [] }) : { state: "pending", line: "", findings: [] };

  // ---- 1. Understand
  const tender: Step = {
    id: "tender", phase: 1, title: t("Tender selected"), state: "done", line: words.agencyOf(s), needs: [],
    what: t("The public listing from Etimad, the government tender portal."), why: t("Everything starts from the real listing."),
    findings: [{ ok: true, text: words.titleOf(s) }, { ok: true, text: t("Published on {date}", { date: day(s.published) }) }],
    next: t("Read what the tender asks for."),
  };
  const unclear = [...answers.values()].filter((a) => a.status === "unclear");
  const requirements: Step = {
    id: "requirements", phase: 1, title: t("Requirements read"), needs: ["tender"], tab: "readiness",
    what: t("The mandatory requirements in the tender documents."), why: t("Missing one mandatory requirement can rule out the whole bid."),
    ...(!hasNeeds ? { state: "attention" as State, line: t("Missing information"), findings: [{ ok: null, text: t("We only have the public listing. It has no requirements.") }] }
      : { state: (unclear.length ? "attention" : facts.read ? "done" : "pending") as State,
        line: unclear.length ? t("Unclear: {names}", { names: list(unclear.map((a) => a.id)) }) : t("Requirements found: {n}", { n: s.requirements.length }),
        findings: s.requirements.map((r) => ({ ok: answers.get(r.id)?.status === "unclear" ? null : true, text: `${own(r.id)} · ${own(r.text)}` })) }),
    next: hasNeeds ? t("Compare each requirement with our company.") : askFor,
  };

  // ---- 2. Check our company and the rules
  const fits = facts.fit && facts.fit.fit_with_our_sectors >= goodFit;
  const sector: Step = {
    id: "sector", phase: 2, title: t("Business sector"), needs: ["tender"], tab: "readiness",
    what: t("Whether the title looks like the work we do."), why: t("It helps us skip tenders for other industries. It is not the chance of winning."),
    ...(facts.fit ? { state: (fits ? "done" : "attention") as State, line: words.matchName(words.match(facts.fit.fit_with_our_sectors, goodFit)),
      findings: [{ ok: fits, text: t("Closest sector: {name}", { name: words.sector(Object.entries<number>(facts.fit.most_likely_sectors).sort((a, b) => b[1] - a[1])[0][0]) }) },
        { ok: null, text: t("The agency filed it under: {name}", { name: words.sector(facts.fit.agency_chose) }) }] } : unused(false, "")),
    next: t("If the work is ours, check that we can deliver it."),
  };

  const capability = (id: StepId, tool: Check["tool"], title: string, what: string, why: string, none: string): Step => {
    const checks = facts.checks.filter((c) => c.tool === tool);
    const missed = checks.filter((c) => !c.found.met);
    const covered = missed.length > 0 && missed.every((c) => answers.get(c.requirement)?.status === "met_by_partner");
    const rows = checks.flatMap((c) => checkRows(c).map((r) => ({ ok: r.ok, text: `${own(c.requirement)} · ${own(r.need)} · ${own(r.have)}` })));
    return {
      id, phase: 2, title, needs: ["requirements"], tab: "readiness", what, why,
      ...(!checks.length ? unused(!hasNeeds && t("The tender doesn't say what is needed."), none)
        : { state: (!missed.length ? "done" : covered || !finished ? "attention" : "failed") as State, findings: rows,
          line: !missed.length ? t("We have what is needed") : covered ? t("Gap covered by a partner") : t("Gap in {names}", { names: list(missed.map((c) => c.requirement)) }) }),
      next: missed.length ? t("Look for a partner who may cover the gap.") : hasNeeds ? t("Nothing more to do here.") : askFor,
    };
  };
  const certificates = capability("certificates", "check_certifications", t("Certificates"), t("The certificates and licences the tender asks for."), t("An expired or missing certificate can rule us out."), t("No certificate is asked for."));
  const people = capability("people", "check_team", t("Team"), t("Whether enough people with the right job are free."), t("We must be able to start on time."), t("No team is asked for."));
  const projects = capability("projects", "check_experience", t("Past projects"), t("Similar projects we have finished."), t("Agencies want proof that we have done this before."), t("No past project is asked for."));

  const regulations: Step = {
    id: "regulations", phase: 2, title: t("Regulations"), needs: ["tender"], tab: "regulations",
    what: t("The articles of the procurement law that apply to this tender."), why: t("There are two laws. Using the wrong one gives the wrong limits."),
    ...(facts.articles.length ? { state: "done" as State, line: words.law(s.law), findings: facts.articles.map((a) => ({ ok: null, text: words.article(a.source) })) } : unused(false, "")),
    next: t("Use these limits when we choose a partner."),
  };

  // ---- 3. Close the gaps and check the money
  const chosen = result?.partner;
  const searches = [...facts.partners.entries()];
  const someone = searches.length > 0 && searches.every(([, r]) => r.partners.some((p: any) => p.usable));
  const partner: Step = {
    id: "partner", phase: 3, title: t("Partner search"), needs: ["certificates", "people", "projects", "regulations"], tab: "readiness", optional: true,
    what: t("Whether a partner has what we lack, and whether the law allows it."), why: t("A partner can turn a “no” into a “yes”, but the law limits their share."),
    ...(!searches.length ? unused(!hasNeeds && t("The tender doesn't say what is needed."), t("We have no gap to fill."))
      : { state: (chosen || (!finished && someone) ? "done" : finished || !someone ? (finished ? "failed" : "attention") : "done") as State,
        line: chosen ? chosen.name : someone ? t("Possible partners found") : t("No partner may cover the gap"),
        findings: searches.flatMap(([id, r]) => r.partners.length ? r.partners.map((p: any) => ({ ok: p.usable, text: `${own(id)} · ${own(p.name)} · ${partnerVerdict(p, r)}` })) : [{ ok: false, text: `${own(id)} · ${t("No partner has all of this.")}` }]) }),
    next: chosen ? t("Agree terms, and ask the agency for written approval.") : !hasNeeds ? askFor : finished && !searches.length ? t("Nothing more to do here.") : searches.length && !someone ? t("Without this requirement we can't bid.") : t("Include the partner's share in the costs."),
  };
  const money = result ? result.finance : facts.options[0];
  const missed = [...answers.values()].some((a) => a.status === "not_met");
  const finance: Step = {
    id: "finance", phase: 3, title: t("Finances"), needs: ["requirements", "partner"], tab: "finances",
    what: t("All costs, the profit, and our lowest acceptable margin."), why: t("Winning a contract that loses money is worse than not bidding."),
    ...(!money ? unused(missed ? t("Not calculated, because a mandatory requirement is missing.") : t("Not calculated, because information is missing."), "")
      : { state: (money.meets_policy ? "done" : finished && result.decision === "no_bid" ? "failed" : "attention") as State,
        line: t("Margin {margin}, minimum {minimum}", { margin: pct(money.margin_pct), minimum: pct(money.minimum_margin_pct) }),
        findings: [{ ok: null, text: `${t("Contract value")}: ${sar(money.contract_value)}` }, { ok: null, text: `${t("Total cost")}: ${sar(money.total_cost)}` },
          { ok: money.meets_policy, text: `${t("Profit")}: ${sar(money.profit)}` },
          ...(facts.compared ? [{ ok: null, text: t("Ways to deliver that we compared: {n}", { n: num(facts.options.length) }) }] : [])] }),
    next: !money && missed ? t("Nothing more to do here.") : !money && finished ? askFor : money && !money.meets_policy ? t("Raise the price or choose another way to deliver.") : t("Use the result in the recommendation."),
  };

  // ---- 4. Decide
  const sentBack = facts.returned.flatMap((e) => e.problems as string[]);
  const recommendation: Step = {
    id: "recommendation", phase: 4, title: t("Recommendation"), needs: ["requirements", "regulations", "finance"], tab: "summary",
    what: t("Fursa writes a recommendation. Then fixed rules compare it with the evidence."), why: t("A recommendation that its evidence doesn't support never reaches you."),
    ...(result ? { state: ({ bid: "done", bid_with_partner: "done", no_bid: "failed" }[result.decision as string] ?? "attention") as State, line: words.decision(result.decision), ...(result.decision === "no_bid" && { label: t("Done") }),
      findings: [{ ok: true, text: t("The recommendation matches the evidence.") }, ...(sentBack.length ? [{ ok: null, text: t("Corrected {n} times before it passed.", { n: facts.returned.length }) }] : [])] }
      : sentBack.length ? { state: "attention" as State, line: t("Needs correction"), findings: sentBack.map((text) => ({ ok: false, text })) }
        : { state: "pending" as State, line: "", findings: [] }),
    next: t("A manager reads it and decides."),
  };
  const lastDecision = s.decisions?.at(-1);
  const managerState: Partial<Step> = status === "pending" ? { state: "waiting", line: t("Waiting for a decision") }
    : status === "approved" ? { state: "done", line: words.status(status, result?.decision) } : status === "rejected" ? { state: "failed", line: t("Rejected"), label: t("Done") }
      : status === "investigated" ? { state: "done", line: t("Asked for more investigation") } : status === "draft" ? { state: "pending", line: t("Not sent yet") } : { state: "pending", line: "" };
  const decided = status === "approved" || status === "rejected";
  const manager: Step = {
    id: "manager", phase: 4, title: t("Manager decision"), needs: ["recommendation"], tab: "summary",
    what: t("A person approves, rejects, or asks for more investigation."), why: t("Fursa advises. Only a person can commit the company."),
    state: "pending", line: "", ...managerState, findings: decided && lastDecision ? [{ ok: status === "approved", text: `${day(lastDecision.at)}${lastDecision.note ? ` · ${lastDecision.note}` : ""}` }] : [],
    next: status === "approved" && result?.decision === "no_bid" ? t("We don't bid. The file is closed.") : status === "approved" && result?.decision === "need_info" ? t("Send the questions through Etimad. Fursa does not send them.") : status === "approved" ? t("The team prepares the bid. Fursa does not send anything to Etimad.") : status === "rejected" ? t("The file is closed. You can run a new analysis if something changes.") : t("The final report follows the decision."),
  };
  const report: Step = {
    id: "report", phase: 4, title: t("Final report"), needs: ["manager"], tab: "history",
    what: t("One document with the decision, the reasons and the evidence."), why: t("Anyone can see later why we decided this."),
    state: decided ? "done" : "pending", line: decided ? t("Ready to print") : "", findings: [], next: decided ? t("Open the report, print it or save it as PDF.") : t("It is ready after the manager decides."),
  };

  const steps = [tender, requirements, sector, certificates, people, projects, regulations, partner, finance, recommendation, manager, report];
  const firstOpen = steps.findIndex((x) => x.state === "pending");
  return steps.map((x, i) => activeSteps.has(x.id) ? { ...x, state: "active", line: t("Checking now") }
    : stopped && i === firstOpen ? { ...x, state: "attention", line: t("Stopped here") } : x);
}

/** The short progress bar at the top of a tender. */
export function stages(steps: Step[]): { name: string; state: State }[] {
  const worst = (...ids: StepId[]): State => {
    const states = steps.filter((s) => ids.includes(s.id)).map((s) => s.state);
    return (["active", "failed", "waiting", "attention", "blocked"] as State[]).find((x) => states.includes(x))
      ?? (states.every((x) => x === "skipped") ? "skipped" : states.every((x) => x === "done" || x === "skipped") ? "done" : "pending");
  };
  return [
    { name: t("Requirements"), state: worst("requirements") }, { name: t("Our company"), state: worst("certificates", "people", "projects", "partner") },
    { name: t("Regulations"), state: worst("regulations") }, { name: t("Finances"), state: worst("finance") },
    { name: t("Recommendation"), state: worst("recommendation") }, { name: t("Manager decision"), state: worst("manager") }, { name: t("Final report"), state: worst("report") },
  ];
}
