"""Turn the official texts in data/sources into citable articles.

Run once: python scripts/build_regulations.py
The result, data/regulations.json, is kept in the repository so that setting up
the demo never depends on a government website being online.
"""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
SOURCES = DATA / "sources"
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u0640]")

URLS = {
    "law-2026": "https://www.uqn.gov.sa/decisions-and-regulations/4001762",
    "regulations-2026": "https://www.uqn.gov.sa/decisions-and-regulations/4002573",
    "decree-2026": "https://www.uqn.gov.sa/decisions-and-regulations/4001759",
    "law-2019": "https://laws.boe.gov.sa/BoeLaws/Laws/LawDetails/24c563f9-7292-49c8-b0fb-aa9800b999f1/1",
    "regulations-2019": "https://web.archive.org/web/2026/https://www.mof.gov.sa/Knowledgecenter/newGovTendandProcLow/Documents/GovT2026.pdf",
}


def read(name: str) -> str:
    text = unicodedata.normalize("NFKC", (SOURCES / name).read_text())
    return INVISIBLE.sub("", text).replace("\xa0", " ")


def tidy(lines: list[str]) -> str:
    return "\n".join(re.sub(r"\s+", " ", line).strip() for line in lines if line.strip())


def numbered_in_order(text: str, heading: str, end: str | None = None) -> dict[int, str]:
    """Split a text whose articles run 1, 2, 3 ... with one heading line each."""
    articles, current = {}, None
    for line in text.split("\n"):
        if end and re.match(end, line.strip()):
            break
        if re.match(heading, line.strip()):
            current = len(articles) + 1
            articles[current] = []
        elif current and not re.match(r"^(الباب|الفصل|القسم) \S+.{0,80}$", line.strip()):
            articles[current].append(line)
    return {n: tidy(lines) for n, lines in articles.items()}


def english_law() -> dict[int, str]:
    text = (SOURCES / "law-2019-en.txt").read_text()
    text = re.sub(r"\n\s*Government Tenders and Procurement Law\s*\n[\s\d]*\n", "\n", text)
    text = re.sub(r"\n(Part|Chapter) \d+:[^\n]*", "\n", text)
    parts = re.split(r"\n\s*Article (\d+) *\n", text)
    found: dict[int, str] = {}
    for number, body in zip(parts[1::2], parts[2::2]):
        found.setdefault(int(number), re.sub(r"\s+", " ", body).strip())
    return found


def regulations_2019(vocabulary: Counter) -> dict[int, str]:
    """The Ministry's PDF prints each regulation article under the law article it explains."""
    found: dict[int, list[list[str]]] = {}
    current = None
    for line in read("law-and-regulations-2019-ar.txt").replace("\x0c", "\n").split("\n"):
        line = line.strip()
        if match := re.fullmatch(r"ال?لائحة المادة (\d+)|الائحة المادة (\d+)", line):
            current = int(match[1] or match[2])
            found.setdefault(current, []).append([])
        elif re.match(r"^النظام \d+$|^المادة$|^الباب ?\||^الفصل ?\||^المادة \d+$", line):
            current = None
        elif current and not re.fullmatch(r"\d+\s*[-.]?", line):
            found[current][-1].append(line)

    def repair(match: re.Match) -> str:
        # The PDF font drops the letter pair "lam-alef" in some words: خلاف becomes خاف.
        # Put it back only when that turns an unknown word into one the other laws use.
        word = match[0]
        best = max(
            (word[:i] + "لا" + word[i + 1:] for i, c in enumerate(word) if c == "ا"),
            key=lambda w: vocabulary[w], default=word)
        return best if vocabulary[best] > 5 * vocabulary[word] else word

    return {
        # An article can be printed several times. Keep the fullest copy.
        number: re.sub(r"[\u0621-\u0652]+", repair, max(map(tidy, copies), key=len))
        for number, copies in found.items() if any(copies)
    }


def main() -> None:
    law_2026 = numbered_in_order(read("law-2026-ar.txt"), r"^المادة [^()]{3,45}:$", r"^\{\{")
    regs_2026 = numbered_in_order(read("regulations-2026-ar.txt"), r"^المادة [^()]{3,45}:$", r"^\{\{")
    boe = read("law-2019-ar.txt")
    boe = boe[boe.index("الباب الأول أحكام عامة"):]
    law_2019 = numbered_in_order(boe, r"^المادة [^():]{3,40}$")
    law_2019 = {n: t for n, t in law_2019.items() if n <= 99}
    vocabulary = Counter(re.findall(r"[\u0621-\u0652]+", " ".join([*law_2026.values(), *regs_2026.values(), *law_2019.values()])))
    for word, count in list(vocabulary.items()):
        for prefix in ("وال", "بال", "ال", "و", "ب", "ل"):
            if word.startswith(prefix) and len(word) - len(prefix) > 3:
                vocabulary[word[len(prefix):]] += count
    regs_2019 = regulations_2019(vocabulary)
    english = english_law()
    decree = read("decree-m76-ar.txt")
    transition = re.search(r"ثالثًا:.*?(?=\nرابعًا:)", decree, re.S)[0]

    out = []

    def add(regime: str, kind: str, name: str, name_ar: str, articles: dict[int, str]) -> None:
        for number, text in sorted(articles.items()):
            out.append({
                "id": f"{kind}-{regime}-{number}", "regime": regime, "kind": kind, "number": number,
                "name": name, "name_ar": name_ar, "text": text,
                "text_en": english.get(number, "") if (regime, kind) == ("2019", "law") else "",
                "url": URLS[f"{kind}-{regime}"],
            })

    add("2019", "law", "2019 Law (M/128)", "نظام المنافسات م/128", law_2019)
    add("2019", "regulations", "2019 Regulations", "اللائحة التنفيذية لنظام م/128", regs_2019)
    add("2026", "law", "2026 Law (M/76)", "نظام المنافسات م/76", law_2026)
    add("2026", "regulations", "2026 Regulations", "اللائحة التنفيذية لنظام م/76", regs_2026)
    out.append({
        "id": "decree-2026-3", "regime": "both", "kind": "decree", "number": 3, "name": "Royal Decree M/76, clause 3",
        "name_ar": "المرسوم الملكي م/76، البند ثالثًا", "text": tidy([transition]), "text_en": "", "url": URLS["decree-2026"],
    })
    (DATA / "regulations.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(Counter(f"{a['kind']}-{a['regime']}" for a in out), "english:", len(english))


if __name__ == "__main__":
    main()
