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
