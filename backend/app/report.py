"""A clean page to print or save as PDF."""

from html import escape

from .db import Assessment, now
from .numbers import DECISIONS, describe

STYLE = """
body{font:15px/1.6 system-ui,sans-serif;color:#1d2a44;max-width:760px;margin:40px auto;padding:0 24px}
h1{font-size:26px;line-height:1.3;margin:0 0 4px} h2{font-size:17px;margin:30px 0 8px}
table{width:100%;border-collapse:collapse} th,td{text-align:start;padding:7px 8px;border-bottom:1px solid #dde2ea;vertical-align:top}
blockquote{margin:8px 0;padding:10px 14px;background:#f3f5f8} .quiet{color:#5a667d} .box{padding:14px 18px;background:#e6f2ef}
button{font:inherit;padding:8px 16px;cursor:pointer} @media print{button{display:none} body{margin:0}}
"""


def _list(title: str, items: list[str]) -> str:
    return f"<h2>{title}</h2><ul>{''.join(f'<li>{escape(i)}</li>' for i in items)}</ul>" if items else ""


def page(run: Assessment, articles: dict) -> str:
    r, tender = run.result, run.case["tender"]
    texts = {q["id"]: q["text"] for q in run.case["requirements"]}
    needs = "".join(
        f"<tr><td>{a['id']}</td><td>{escape(texts.get(a['id'], ''))}</td><td>{escape(a['status'].replace('_', ' '))}</td><td>{escape(a['reason'])}</td></tr>"
        for a in r["requirements"])
    money = ""
    if r["finance"]:
        names = {"contract_value": "Contract value", "labour": "Our team", "partner_cost": "Partner", "other_costs": "Other costs", "overhead": "Overhead",
                 "contingency": "Contingency", "guarantee_cost": "Guarantee", "total_cost": "Total cost", "profit": "Profit"}
        rows = "".join(f"<tr><td>{name}</td><td>SAR {r['finance'][key]:,}</td></tr>" for key, name in names.items() if r['finance'][key])
        money = f"<h2>Money</h2><table>{rows}<tr><td>Margin</td><td>{r['finance']['margin_pct']}% (minimum {r['finance']['minimum_margin_pct']}%)</td></tr></table>"
    law = "".join(
        f"<p>{escape(articles[c['article_id']]['name'])}, article {articles[c['article_id']]['number']}. {escape(c['why'])}</p><blockquote dir='auto'>{escape(c['quote'])}</blockquote>"
        for c in r["citations"])
    words = {"approve": "Approved the recommendation", "reject": "Rejected", "investigate": "Asked for more work"}
    decisions = "".join(f"<li>{words[d['action']]} on {d['at'][:10]}. {escape(d['note'])}</li>" for d in run.decisions) or f"<li>Not decided yet. Status: {run.status}.</li>"
    maker = "an OpenAI model" if run.mode == "live" else "the offline rules, with no AI model"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Tender report {tender['ref']}</title><style>{STYLE}</style>
<button onclick="print()">Print or save as PDF</button>
<p class="quiet">Tender {tender['ref']} · version {run.version} · {now():%d %B %Y}</p>
<h1 dir="auto">{escape(tender['title'])}</h1><p class="quiet" dir="auto">{escape(tender['agency'])}</p>
<div class="box"><b>{DECISIONS[r['decision']]}</b><br>{escape(r['headline'])}</div><p>{escape(r['summary'])}</p>
{f'<h2>Requirements</h2><table>{needs}</table>' if needs else ''}{money}
{_list('Risks', r['risks'])}{_list('Questions for the agency', r['questions'])}{_list('Next steps', r['next_steps'])}
<h2>What the law says</h2>{law}<h2>Manager's decision</h2><ul>{decisions}</ul>
<p class="quiet">Company data used: {escape(describe(run.changes))}. The tender listing is real public data from Etimad. The company, its costs and the requirement
documents marked as simulated are fictional. This recommendation was prepared by {maker} and checked by code. It is not legal advice.</p></html>"""
