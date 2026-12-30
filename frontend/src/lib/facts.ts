/** Reads the agent's real events and keeps what each check found. Nothing is invented here. */

export type Event = { id?: number; at: string; kind: string; [key: string]: any };
export type Check = { tool: "check_certifications" | "check_team" | "check_experience"; requirement: string; asked: any; found: any };
export type Money = {
  finance_id: string; delivery_option: string; delivery_name: string; partner_id: string; contract_value: number; labour: number; other_costs: number; overhead: number;
  contingency: number; partner_cost: number; guarantee_cost: number; total_cost: number; profit: number; margin_pct: number; minimum_margin_pct: number;
  meets_policy: boolean; price_for_minimum_margin: number | null;
};

export type Facts = ReturnType<typeof readFacts>;

export function readFacts(events: Event[]) {
  const calls = new Map(events.filter((e) => e.kind === "tool_call").map((e) => [e.call, e]));
  const answered = new Set(events.filter((e) => e.kind === "tool_result").map((e) => e.call));
  const good = events.filter((e) => e.kind === "tool_result" && e.ok).map((e) => ({ tool: e.tool as string, asked: calls.get(e.call)?.args ?? {}, found: e.result }));
  const of = (tool: string) => good.filter((g) => g.tool === tool);

  // The same question asked twice keeps only the newest answer.
  const checks = new Map<string, Check>();
  for (const g of good) if (["check_certifications", "check_team", "check_experience"].includes(g.tool)) {
    checks.set(JSON.stringify([g.tool, g.asked]), { tool: g.tool as Check["tool"], requirement: g.asked.requirement_id, asked: g.asked, found: g.found });
  }

  const compared = of("compare_delivery_options").at(-1)?.found.options as Money[] | undefined;
  const priced = of("calculate_finances").at(-1)?.found as Money | undefined;
  const articles = new Map<string, any>();
  for (const search of of("search_regulations")) for (const a of search.found.articles) articles.set(a.article_id, a);

  return {
    used: good.map((g) => g.tool),
    current: [...calls.values()].filter((c) => !answered.has(c.call)).map((c) => c.tool as string),
    read: of("read_tender").at(-1)?.found,
    fit: of("predict_fit").at(-1)?.found,
    articles: [...articles.values()],
    checks: [...checks.values()],
    partners: new Map(of("find_partners").map((g) => [g.asked.requirement_id as string, g.found])),
    options: compared ?? (priced ? [priced] : []),
    compared: Boolean(compared),
    returned: events.filter((e) => e.kind === "returned"),
    recommendation: events.filter((e) => e.kind === "recommendation").at(-1)?.result,
  };
}

/** The work starts again each time the manager asks for more. */
export function splitRounds(events: Event[]) {
  const rounds: { events: Event[]; question: string }[] = [{ events: [], question: "" }];
  for (const e of events) {
    rounds.at(-1)!.events.push(e);
    if (e.kind === "decision" && e.action === "investigate") rounds.push({ events: [], question: e.note });
  }
  return rounds;
}
