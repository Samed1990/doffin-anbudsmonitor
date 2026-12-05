import json
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OSLO = ZoneInfo("Europe/Oslo")
UNKNOWN = "Ikke oppgitt"
ACTIVE = "Aktiv konkurranse"
PLANNED = {"Planlagt anskaffelse", "Veiledende kunngjøring"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def local_date(value):
    if not value:
        return None
    if len(value) == 10:
        return date.fromisoformat(value)
    stamp = datetime.fromisoformat(value)
    return (stamp.astimezone(OSLO) if stamp.tzinfo else stamp).date()


def cpv(value):
    digits = re.sub(r"[\s-]", "", str(value))
    return digits[:8] if re.fullmatch(r"[0-9]{8,9}", digits) else ""


def classify(hit, days, changed=False, deadline_passed=False):
    types = set(hit.get("allTypes") or []) | {hit.get("type")}
    status = hit.get("status")
    if status == "CANCELLED":
        return "Avlyst"
    if "CANCELLED_OR_MISSING_CONCLUSION_OF_CONTRACT" in types:
        return "Avlyst eller uten kontraktsinngåelse"
    if "CHANGE_OF_CONCLUSION_OF_CONTRACT" in types or changed:
        return "Endring"
    if "ANNOUNCEMENT_OF_INTENT" in types:
        return "Intensjonskunngjøring"
    if status == "AWARDED" or types & {"RESULT", "ANNOUNCEMENT_OF_CONCLUSION_OF_CONTRACT"}:
        return "Resultat / tildeling"
    if "ADVISORY_NOTICE" in types:
        return "Veiledende kunngjøring"
    if types & {"PLANNING", "PRE_ANNOUNCEMENT", "NOTICE_ON_BUYER_PROFILE"}:
        return "Planlagt anskaffelse"
    if status == "EXPIRED" or deadline_passed or (days is not None and days < 0):
        return "Utgått"
    if status == "ACTIVE" and types & {"COMPETITION", "ANNOUNCEMENT_OF_COMPETITION",
                                      "QUALIFICATION_SCHEME", "DYNAMIC_PURCHASING_SCHEME"}:
        return ACTIVE
    return "Uavklart status"


# Enkeltkoder i disse divisjonene er for generiske til å avgjøre relevans alene.
GENERIC_DIVISIONS = {"41", "48", "79"}
# Byggearbeider (divisjon 45) teller alltid, også når hoved-CPV er en tjeneste som drift og vedlikehold.
DECISIVE_DIVISIONS = {"45"}
# Paraplykoder som ligger i mange kunngjøringer som sekundærkode.
UMBRELLA_CODES = {"41000000", "48100000", "90000000"}


def fits_main_cpv(locations, matches, rules):
    """Avvis treff der hoved-CPV ligger utenfor fagområdene og ingen byggekode støtter treffet."""
    mains = {code for _, kind, code in locations if kind == "Hoved-CPV"}
    if not mains:
        return True
    # En paraplykode teller bare når hoved-CPV ligger i samme divisjon.
    strong = [m for m in matches if m["code"] not in UMBRELLA_CODES or any(c[:2] == m["code"][:2] for c in mains)]
    if not strong:
        return False
    if any(m["code"][:2] in DECISIVE_DIVISIONS for m in strong):
        return True
    approved = {code[:2] for codes in rules["exact"].values() for code in codes}
    approved |= {prefix[:2] for prefix in rules["prefixes"]}
    return any(code[:2] in approved - GENERIC_DIVISIONS for code in mains)


def worth_downloading(codes, rules):
    """Nødvendig vilkår for fits_main_cpv ut fra søketreffets CPV-koder alene.

    Hoved-CPV står bare i XML-en, og Doffin tillater få nedlastinger per minutt.
    Alle kodene i treffet regnes derfor som mulig hoved-CPV, og en paraplykode
    teller bare med en annen kode i samme divisjon.
    """
    codes = {cpv(code) for code in codes or [] if cpv(code)}
    matches = find_matches([("Søketreff", "CPV", code) for code in sorted(codes)], rules, "")
    strong = [m for m in matches if m["code"] not in UMBRELLA_CODES
              or any(c != m["code"] and c[:2] == m["code"][:2] for c in codes)]
    if not strong:
        return False
    if any(m["code"][:2] in DECISIVE_DIVISIONS for m in strong):
        return True
    approved = {code[:2] for group in rules["exact"].values() for code in group}
    approved |= {prefix[:2] for prefix in rules["prefixes"]}
    return any(code[:2] in approved - GENERIC_DIVISIONS for code in codes)


def find_matches(locations, rules, description):
    matches = []
    for scope, kind, value in locations:
        code = cpv(value)
        if not code or any(code.startswith(prefix) for prefix in rules["exclude"]):
            continue
        categories = [(group, "Eksakt kode") for group, codes in rules["exact"].items() if code in codes]
        # Samleprofilen i Word gjentar kodene fra de mer presise fagprofilene.
        if len(categories) > 1:
            categories = [entry for entry in categories if entry[0] != "Øvrige godkjente koder"]
        for prefix, group in rules["prefixes"].items():
            if code.startswith(prefix):
                categories.append((group, f"Prefiks {prefix}"))
        for parent, rule in rules["subcategories"].items():
            if code.startswith(rule["prefix"]):
                reason = f"Kode eller underkode av {parent}"
                words = [term for term in rule["terms"] if term in description.casefold()]
                if words:
                    reason += " · Søkeord: " + ", ".join(words)
                categories.append((rule["category"], reason))
        for group, reason in categories:
            match = dict(code=code, category=group, scope=scope, kind=kind, reason=reason)
            if match not in matches:
                matches.append(match)
    return matches
