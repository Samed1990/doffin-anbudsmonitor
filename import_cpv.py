"""Gjenskaper den lesbare CPV-listen fra det lokale Word-dokumentet."""
import json
import re
import shlex
from pathlib import Path
from zipfile import ZipFile

from defusedxml import ElementTree

ROOT = Path(__file__).resolve().parent
HEADINGS = {
    "vann & avløp": "Vann, avløp og rør",
    "aqua og fiskeoppdrett": "Havbruk",
    "trafikksikkerhet": "Trafikksikkerhet",
    "analytics profil": "Øvrige godkjente koder",
    "vvs - norge": "VVS og tekniske produkter",
    "begrenset mot cpv": "Verktøy og utstyr",
    "cpv koder (ny)": "Materiell og utstyr",
    "avfallsbeholder cpv": "Avfall og miljø",
}


def paragraphs(path):
    with ZipFile(path) as document:
        root = ElementTree.fromstring(document.read("word/document.xml"))
    for paragraph in root.findall(".//{*}p"):
        yield "".join(n.text or "" for n in paragraph.findall(".//{*}t")).strip()


def read_wordlist(path):
    lines = [line for line in paragraphs(path) if line]
    if len(lines) < 3 or lines[0] != "Ordliste" or not lines[1].startswith("De vanligste uttrykkene"):
        raise ValueError("Kontroller overskrift og innledning i ordlisten.")
    return list(dict.fromkeys(lines[2:]))


def read_search_terms(path, rules):
    profiles = {"sprinkler": "Sprinkler", "aqua og fiskeoppdrett": "Havbruk",
                "sykkeltellere": "Samferdsel", "vvs - norge": "VVS",
                "begrenset mot cpv": "Verktøy og utstyr", "avfallsbeholder": "Avfall"}
    suggestions = {}
    group = None
    for line in paragraphs(path):
        if line.casefold().startswith("brødrene dahl"):
            group = next((name for key, name in profiles.items() if key in line.casefold()), None)
        elif group and line.startswith("Søkeord:"):
            words = shlex.split(line.partition(":")[2])
            suggestions[group] = list(dict.fromkeys(
                word.rstrip("*").lower() for word in words if not word.startswith("-")
            ))
    for group, source, codes in [
        ("Bygg, anlegg og samferdsel", "Vei, anlegg og installasjon", ["34923000", "34928100", "34928230", "45233126"]),
        ("Vann, avløp og rør", "Vann, avløp og rør", ["39350000", "42122000", "45232152", "45232440"]),
    ]:
        suggestions[group] = [rules["exact"][source][code].split("i forbindelse med ")[-1].lower()
                              for code in codes]
    return suggestions


def read_rules(path):
    groups = {}
    descendants = {}
    group = "Vei, anlegg og installasjon"
    terms = []
    for line in paragraphs(path):
        if line.lower().startswith("brødrene dahl"):
            group = next((name for key, name in HEADINGS.items() if key in line.lower()), None)
            terms = []
        if line.startswith("Søkeord:"):
            terms = line.partition(":")[2].strip().lower().split()
        match = re.fullmatch(r"(\d{8})\s+(.+)", line)
        if not match:
            continue
        code, label = match.groups()
        if group is None:
            raise ValueError(f"Ukjent CPV-profil for {code}")
        if "(inkluderer underkoder)" in label.lower():
            descendants[code] = {"prefix": code.rstrip("0"), "category": group, "terms": terms}
        else:
            groups.setdefault(group, {})[code] = label
    return {"exact": groups, "subcategories": descendants, "prefixes": {}, "exclude": []}


if __name__ == "__main__":
    wordlist = ROOT / "CPV - KUN ORDLISTE.docx"
    if wordlist.exists():
        words = read_wordlist(wordlist)
        (ROOT / "config/ordliste.txt").write_text("\n".join(words) + "\n", encoding="utf-8")
        print(f"{len(words)} ord og fraser.")
    rules = read_rules(ROOT / "CPV.docx")
    suggestions = read_search_terms(ROOT / "CPV.docx", rules)
    (ROOT / "config/search_terms.json").write_text(
        json.dumps(suggestions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "config/cpv_codes.json").write_text(
        json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    codes = set().union(*rules["exact"].values(), rules["subcategories"])
    print(f"{len(codes)} unike godkjente koder, {len(rules['subcategories'])} underkoderegler.")
