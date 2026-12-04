"""Gjenskaper den lesbare CPV-listen fra det lokale Word-dokumentet."""
import json
import re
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


def read_rules(path):
    with ZipFile(path) as document:
        root = ElementTree.fromstring(document.read("word/document.xml"))
    groups = {}
    descendants = {}
    group = "Vei, anlegg og installasjon"
    terms = []
    for paragraph in root.findall(".//{*}p"):
        line = "".join(n.text or "" for n in paragraph.findall(".//{*}t")).strip()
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
    rules = read_rules(ROOT / "CPV.docx")
    (ROOT / "config/cpv_codes.json").write_text(
        json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    codes = set().union(*rules["exact"].values(), rules["subcategories"])
    print(f"{len(codes)} unike godkjente koder, {len(rules['subcategories'])} underkoderegler.")
