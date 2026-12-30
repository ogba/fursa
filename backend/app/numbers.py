"""Counts for the dashboard and the monitoring page, and the difference between two versions."""

from collections import Counter

from sqlalchemy import func, select

from . import ml
from .company import Changes, load
from .config import settings
from .db import Activity, Assessment, Event, Tender, session

DECISIONS = {
    "bid": "Bid", "bid_with_partner": "Bid with a partner", "revise_price": "Revise the price",
    "no_bid": "Don't bid", "need_info": "Ask for more information",
}


def cost(usage: dict) -> float:
    """Estimated US dollars for one run."""
    s = settings()
    cached = usage.get("cached", 0)
    fresh = usage.get("input", 0) - cached
    return round((fresh * s.price_input + cached * s.price_cached + usage.get("output", 0) * s.price_output) / 1_000_000, 4)


def is_test(run: Assessment) -> bool:
    """A what-if version uses changed company data. It is a test, not a real answer."""
    return run.changes != Changes().model_dump()


def outcome(run: Assessment) -> str:
    """The manager agrees with the advice, and the advice can be "don't bid" or "ask first"."""
    advice = (run.result or {}).get("decision")
    if run.status == "approved" and advice == "no_bid":
        return "rejected"
    return "questions" if run.status == "approved" and advice == "need_info" else run.status


def dashboard() -> dict:
    ours = load()["profile"]["sectors"]
    with session() as s:
        def count(*where) -> int:
            return s.scalar(select(func.count()).select_from(Tender).where(*where))

        newest = s.scalar(select(func.max(Tender.published)))
        fits = Tender.ml_fit >= settings().good_fit
        tenders = {
            "total": count(), "newest": newest.isoformat(), "match": count(fits), "hidden": count(fits, Tender.sector.not_in(ours)),
        }
        recent = s.scalars(select(Tender).where(fits).order_by(Tender.published.desc(), Tender.ml_fit.desc()).limit(6)).all()
        runs = s.scalars(select(Assessment)).all()
        activity = s.scalars(select(Activity).order_by(Activity.at.desc()).limit(8)).all()
    real = sorted((r for r in runs if not is_test(r)), key=lambda r: r.version)
    decided = {r.tender_ref: r for r in real if r.status in ("approved", "rejected")}.values()  # the newest decision for each tender
    newest = {r.tender_ref: r for r in real}.values()  # an old draft is no longer in progress
    waiting = [r for r in real if r.status == "pending"]
    statuses = Counter(outcome(r) for r in [*decided, *waiting, *(r for r in newest if r.status not in ("approved", "rejected", "pending"))])
    decisions = Counter(r.result["decision"] for r in runs if r.result)
    return {
        "tenders": tenders,
        "statuses": statuses,
        "decisions": [{"id": k, "name": name, "count": decisions[k]} for k, name in DECISIONS.items()],
        "approved_value": sum(r.result["finance"]["contract_value"] for r in decided if outcome(r) == "approved" and r.result["finance"]),
        "recent": [{"ref": t.ref, "title": t.title, "agency": t.agency, "published": t.published.isoformat(), "fit": t.ml_fit} for t in recent],
        "activity": [{"at": a.at.isoformat(), "who": a.who, "what": a.what, "simulated": a.simulated} for a in activity],
    }


def monitoring() -> dict:
    with session() as s:
        runs = s.scalars(select(Assessment).order_by(Assessment.created_at.desc())).all()
        logs = s.scalars(select(Event.data)).all()
    live = [r for r in runs if r.mode == "live"]
    tools: dict[str, dict] = {}
    for event in logs:
        if event["kind"] == "tool_result":
            row = tools.setdefault(event["tool"], {"tool": event["tool"], "calls": 0, "errors": 0, "seconds": 0.0})
            row["calls"] += 1
            row["errors"] += not event["ok"]
            row["seconds"] += event["seconds"]
    for row in tools.values():
        row["seconds"] = round(row["seconds"] / row["calls"], 2)
    finished = [r for r in live if r.result]
    return {
        "model": ml.card(),
        "runs": {
            "total": len(runs), "live": len(live), "failed": sum(r.status == "failed" for r in runs),
            "returned": sum(e["kind"] == "returned" for e in logs),
            "tokens": sum(r.usage.get("input", 0) + r.usage.get("output", 0) for r in live),
            "cost": round(sum(cost(r.usage) for r in live), 4),
            "average_seconds": round(sum(r.seconds for r in finished) / len(finished), 1) if finished else None,
        },
        "tools": sorted(tools.values(), key=lambda row: -row["calls"]),
        "recent": [
            {"id": r.id, "title": r.case["tender"]["title"], "mode": r.mode, "status": r.status, "seconds": r.seconds,
             "tokens": r.usage.get("input", 0) + r.usage.get("output", 0), "cost": cost(r.usage)}
            for r in runs[:12]
        ],
    }


def describe(changes: dict) -> str:
    """Say in words what was changed for this version."""
    c, parts = Changes(**changes), []
    parts += [f"{role}: {people} fewer" for role, people in c.unavailable_people.items() if people]
    if c.cost_increase_pct:
        parts.append(f"costs {c.cost_increase_pct:+g}%")
    parts += [f"without {name}" for name in c.removed_certifications]
    parts += [f"partner {partner} not available" for partner in c.unavailable_partners]
    if c.extra_requirement:
        parts.append(f"new requirement: {c.extra_requirement}")
    return ", ".join(parts) or "Original company data"


def facts(run: Assessment) -> dict[str, str]:
    result = run.result or {}
    finance = result.get("finance") or {}
    rows = {
        "What changed": describe(run.changes),
        "Recommendation": DECISIONS.get(result.get("decision"), "None yet"),
        "Partner": (result.get("partner") or {}).get("name", "None"),
        "Margin": f"{finance['margin_pct']}%" if finance else "Not calculated",
        "Profit": f"SAR {finance['profit']:,}" if finance else "Not calculated",
        "Decided by": "OpenAI model" if run.mode == "live" else "Offline rules",
    }
    for answer in result.get("requirements", []):
        rows[f"Requirement {answer['id']}"] = answer["status"].replace("_", " ").capitalize()
    return rows


def differences(old: Assessment, new: Assessment) -> list[dict]:
    before, after = facts(old), facts(new)
    names = list(dict.fromkeys([*before, *after]))
    return [{"name": n, "old": before.get(n, "—"), "new": after.get(n, "—"), "changed": before.get(n) != after.get(n)} for n in names]
