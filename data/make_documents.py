"""Make the PDF file of every mock tender in tenders.json.

    uv run --with playwright data/make_documents.py

Run it again after you change tenders.json. It needs Chromium (playwright install chromium)
and the fonts in frontend/node_modules (npm ci).
"""

import json
from datetime import date, timedelta
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
LOGOS = HERE.parent / "frontend/public/logos"
FONTS = HERE.parent / "frontend/node_modules/@fontsource/ibm-plex-sans-arabic/files"

STYLE = """
@page { size: A4; margin: 24mm 20mm 22mm; @bottom-left { content: "%(reference)s"; font: 8pt Plex; color: #667; } @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 8pt Plex; color: #667; }
  @top-left { content: "%(agency)s"; font: 8pt Plex; color: #667; } @top-right { content: "Mock document for a demo"; font: 8pt Plex; color: #667; } }
@page cover { margin: 0; @bottom-left { content: none; } @bottom-right { content: none; } @top-left { content: none; } @top-right { content: none; } }
* { box-sizing: border-box; } body { margin: 0; font: 10.5pt/1.65 Plex; color: #1c2430; -webkit-print-color-adjust: exact; } p, h1, h2, h3, ol, ul { margin: 0; }
.cover { page: cover; height: 297mm; padding: 24mm 22mm 20mm; display: flex; flex-direction: column; background: linear-gradient(var(--c), var(--c)) no-repeat 0 0 / 100%% 176mm; color: #fff; break-after: page; position: relative; overflow: hidden; }
.who { display: flex; align-items: center; gap: 5mm; } .plate { background: #fff; border-radius: 2mm; padding: 3mm; width: 24mm; height: 24mm; } .plate svg { width: 18mm; height: 18mm; display: block; } .who b { font-size: 14pt; display: block; line-height: 1.3; } .who span { font-size: 12pt; opacity: .85; }
.kind { margin-top: 34mm; font-size: 11pt; opacity: .85; } .cover h1 { font-size: 31pt; line-height: 1.2; font-weight: 600; max-width: 145mm; margin-top: 3mm; } .cover .ar { font-size: 19pt; margin-top: 5mm; direction: rtl; text-align: left; font-weight: 500; opacity: .92; }
.facts { margin-top: auto; color: #1c2430; display: grid; grid-template-columns: 1fr 1fr; gap: 6mm 14mm; padding-top: 6mm; } .facts div { border-top: .4mm solid #cfd6de; padding-top: 2.5mm; } .facts small { display: block; color: #5a6675; font-size: 9pt; } .facts b { font-size: 12.5pt; font-weight: 600; }
.mock { margin-top: 9mm; font-size: 9pt; color: #5a6675; }
h2 { font-size: 16pt; font-weight: 600; color: var(--c); margin: 9mm 0 3mm; break-after: avoid; } h2:first-child { margin-top: 0; } h3 { font-size: 11pt; font-weight: 600; margin-top: 3mm; break-after: avoid; } p + p { margin-top: 3mm; }
table { width: 100%%; border-collapse: collapse; margin-top: 3mm; break-inside: avoid; } th { text-align: left; font-weight: 600; background: var(--c); color: #fff; padding: 2mm 3mm; font-size: 9.5pt; } td { padding: 2.3mm 3mm; border-bottom: .25mm solid #d5dbe2; vertical-align: top; } td:first-child { width: 52%%; } .plain td:first-child { width: 34%%; color: #5a6675; } td.n { text-align: right; } .keep { white-space: nowrap; }
.need { border-top: .25mm solid #c3cbd4; padding: 3.2mm 0; break-inside: avoid; } p + .need { margin-top: 4mm; } .need:last-child { border-bottom: .25mm solid #c3cbd4; } .need b { font-weight: 600; } .need small { display: block; color: #5a6675; font-size: 9pt; margin-top: 1mm; }
.list li { margin: 1.5mm 0 0 5mm; padding-left: 1mm; } .new { break-before: page; } .field { display: grid; grid-template-columns: 55mm 1fr; gap: 4mm; margin-top: 7mm; } .field i { border-bottom: .3mm solid #8893a0; }
"""


def day(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def table(head: list[str], rows: list[list[str]]) -> str:
    return "<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>" for row in rows) + "</table>"


def plain(rows: list[tuple[str, str]]) -> str:
    return "<table class='plain'>" + "".join(f"<tr><td>{name}</td><td>{value}</td></tr>" for name, value in rows) + "</table>"


def evidence(text: str) -> str:
    if "available" in text:
        return "Names and CVs of the proposed people."
    if "completed project" in text:
        return "A completion letter from the customer of each project."
    if "must hold" in text:
        return "A copy of each valid document."
    return "A short description."


def page(t: dict) -> str:
    closing, issued = date.fromisoformat(t["closing"]), date.fromisoformat(t["issued"])
    value = f"SAR {t['value']:,}" if t["value"] else "To be agreed"
    parts, number = [], iter(range(1, 20))

    def add(title: str, body: str) -> None:
        parts.append(f"<h2>{next(number)}. {title}</h2>{body}")

    add("Introduction", "".join(f"<p>{escape(p)}</p>" for p in t["background"]))
    add("Scope of work", "".join(f"<h3>{escape(name)}</h3><p>{escape(text)}</p>" for name, text in t["scope"]))
    if t["deliverables"]:
        add("Deliverables and schedule", table(["Deliverable", "Due"], t["deliverables"]))
        add("Service levels", table(["What we measure", "Target"], t["levels"]))
    needs = "".join(f"<div class='need'><b>M{i}.</b> {escape(text)}<small>Evidence: {evidence(text)}</small></div>" for i, text in enumerate(t["requirements"], 1))
    add("Mandatory requirements", f"<p>An offer that misses one of these requirements will be excluded.</p>{needs}")
    if t["value"]:
        team = ", ".join(f"<span class='keep'>{r}</span>" for r in t["team"].split(", "))
        add("Contract", plain([("Contract value", value), ("Duration", f"{t['months']} months"), ("Team", team), ("Other costs", t["other_costs"])]) +
            "<p style='margin-top:3mm'>Payment follows the deliverables in this document. Each invoice is paid within 30 days after the agency accepts the work.</p>")
    else:
        add("Contract", "<p>The contract value and the duration will be agreed later.</p>")
    add("How offers are scored", table(["Part of the offer", "Points"], [["Understanding and plan", "20"], ["Team and experience", "25"], ["Quality and risk", "15"], ["Price", "40"]]) +
        "<p style='margin-top:3mm'>An offer needs at least 42 of the 60 technical points to continue. The lowest price receives 40 points.</p>")
    add("Dates", plain([("Tender published", day(issued)), ("Questions close", day(closing - timedelta(days=10))), ("Closing date", f"{day(closing)}, 14:00"),
                        ("Offers opened", day(closing + timedelta(days=1))), ("Decision expected", day(closing + timedelta(days=30)))]))
    add("How to send an offer", "<ul class='list'><li>Send the technical offer and the price in two separate files.</li><li>Write the reference number on every page.</li>"
        f"<li>Offers stay valid for 90 days.</li><li>Send questions in writing to tenders@{t['logo']}.example before the questions close.</li></ul>")
    if t["deliverables"]:
        parts.append("<h2 class='new'>Annex A. Bidder form</h2><p>Fill in this form and put it on the first page of the technical offer.</p>" + "".join(
            f"<div class='field'><span>{f}</span><i></i></div>" for f in ("Company name", "Commercial Registration number", "Contact person", "Phone and email", "Total price in SAR", "Name of the signatory", "Signature and date")))

    logo = (LOGOS / f"{t['logo']}.svg").read_text()
    faces = "".join(f"@font-face {{ font-family: Plex; font-weight: {w}; src: url('file://{FONTS}/ibm-plex-sans-arabic-{s}-{w}-normal.woff2'); unicode-range: {r}; }}"
                    for w in (400, 500, 600) for s, r in (("latin", "U+0-2FF, U+2000-206F"), ("arabic", "U+600-6FF, U+FE70-FEFF")))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{escape(t['title'])}</title><style>:root {{ --c: {t['color']}; }} {faces} {STYLE % {k: t[k] for k in ('reference', 'agency')}}</style>
<section class="cover"><div class="who"><div class='plate'>{logo}</div><div><b>{escape(t['agency'])}</b><span dir="rtl">{t['agency_ar']}</span></div></div>
<p class="kind">Request for proposals</p><h1>{escape(t['title'])}</h1><p class="ar">{t['title_ar']}</p>
<div class="facts"><div><small>Reference number</small><b>{t['reference']}</b></div><div><small>Published</small><b>{day(issued)}</b></div><div><small>Estimated value</small><b>{value}</b></div><div><small>Offers close</small><b>{day(closing)}</b></div></div>
<p class="mock">MOCK TENDER DOCUMENT. Made for this demo. {escape(t['agency'])} does not exist.</p></section>
<main>{''.join(parts)}</main></html>"""


if __name__ == "__main__":
    folder = HERE / "documents"
    folder.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for tender in json.loads((HERE / "tenders.json").read_text()):
            source = folder / "page.html"
            source.write_text(page(tender))
            tab = browser.new_page()
            tab.goto(f"file://{source}")
            tab.evaluate("document.fonts.ready")
            tab.pdf(path=folder / f"{tender['id']}.pdf", prefer_css_page_size=True, print_background=True, tagged=True)
            tab.close()
            source.unlink()
            print(tender["id"], "done")
        browser.close()
