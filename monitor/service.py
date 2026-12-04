"""En kjøring fra søk til lokal rapport. Bare CLI kan be om e-post."""
import os
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from filelock import FileLock, Timeout

from .api import AccessError, DataError, Doffin
from .core import ACTIVE, OSLO, PLANNED, ROOT, find_matches, local_date, read_json, write_json
from .notices import build_notice


def collect(client, start, end, focus, at, raw, rules, delivered=()):
    errors, records, hits = [], [], {}
    day = start
    while day <= end:
        try:
            hits.update(client.search(day, raw, errors))
        except AccessError:
            raise
        except DataError as exc:
            errors.append(f"{day}: {exc}")
        day += timedelta(days=1)
    for notice_id, hit in hits.items():
        try:
            published = local_date(hit.get("publicationDate"))
            if published is None:
                raise DataError("Publiseringsdato mangler.")
            if not start <= published <= end:
                raise DataError("Publiseringsdato utenfor søkeperioden.")
            if "T" in hit["publicationDate"]:
                stamp = datetime.fromisoformat(hit["publicationDate"])
                if (stamp if stamp.tzinfo else stamp.replace(tzinfo=OSLO)) > at:
                    continue
            if notice_id in delivered:
                continue
            # Søketreffet har alle CPV-koder; unngå nedlasting av XML for treff som uansett ikke matcher.
            codes = hit.get("cpvCodes")
            if codes and not find_matches([("Søketreff", "CPV", code) for code in codes], rules, ""):
                continue
            xml = None
            try:
                xml = client.detail(notice_id)
                (raw / f"{notice_id}.xml").write_bytes(xml)
                record = build_notice(hit, xml, rules, at, published)
            except AccessError:
                raise
            except DataError as exc:
                errors.append(f"{notice_id}: {exc}")
                record = build_notice(hit, None, rules, at, published)
            if record:
                record["period"] = "Etterslep" if published < focus else "Rapportperiode"
                records.append(record)
        except AccessError:
            raise
        except (ValueError, TypeError, AttributeError, KeyError, DataError) as exc:
            reason = str(exc) if isinstance(exc, DataError) else "Ukjent dato eller feltformat."
            errors.append(f"{notice_id}: {reason}")
    records.sort(key=lambda row: (row["period"] == "Etterslep", row["status"] != ACTIVE,
                                  row["deadline"] or "9999", row["id"]))
    current = [r for r in records if r["period"] != "Etterslep"]
    counts = Counter(category for r in records for category in r["categories"])
    return dict(start=start.isoformat(), end=end.isoformat(), focus=focus.isoformat(),
                at=at.isoformat(timespec="seconds"), fetched=len(hits), errors=errors,
                complete=not errors, records=records, categories=dict(counts.most_common()),
                active=sum(r["status"] == ACTIVE for r in current), relevant=len(current),
                planned=sum(r["status"] in PLANNED for r in current), catchup=len(records)-len(current))


def data_directory():
    local = Path(os.environ["LOCALAPPDATA"]) / "Doffin-monitor" if os.getenv("LOCALAPPDATA") else ROOT
    if local != ROOT:
        load_dotenv(local / ".env", override=False)
    load_dotenv(ROOT / ".env", override=False)
    return Path(os.getenv("DOFFIN_DATA_DIR") or local)


def run(start=None, end=None, *, send=False, catch_up=True, work=None, client=None, at=None):
    from .mail import send_report
    from .reports import export

    work = Path(work) if work else data_directory()
    settings = read_json(ROOT / "config/settings.json")
    rules = read_json(ROOT / "config/cpv_codes.json")
    at = (at or datetime.now(OSLO)).astimezone(OSLO)
    automatic_period = start is None and end is None
    focus = start or end or at.date()
    end = end or focus
    if focus > end or end > at.date():
        raise DataError("Velg en avsluttet eller pågående periode med gyldig start- og sluttdato.")
    state_dir = work / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_path = state_dir / "delivery.json"
    try:
        with FileLock(str(state_dir / "monitor.lock"), timeout=0):
            ledger = read_json(state_path) if state_path.exists() else {"seen": {}, "last": None}
            start = focus
            if automatic_period and catch_up:
                window = settings["catch_up_days"]
                if type(window) is not int or window < 0:
                    raise DataError("catch_up_days må være et ikke-negativt heltall.")
                start = focus - timedelta(days=window)
                if ledger["last"] and window:
                    start = min(start, date.fromisoformat(ledger["last"]) - timedelta(days=window))
            own_client = client is None
            client = client or Doffin(os.getenv("DOFFIN_API_KEY"))
            folder = work / "output" / (at.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
            raw = folder / "originaler"
            raw.mkdir(parents=True)
            try:
                delivered = ledger["seen"] if send and automatic_period else ()
                report = collect(client, start, end, focus, at, raw, rules, delivered)
            finally:
                if own_client:
                    client.session.close()
            export(report, folder)
            if send:
                send_report(report, folder, settings)
                if report["complete"] and automatic_period:
                    ledger["last"] = end.isoformat()
                    ledger["seen"].update({r["id"]: r["published"] for r in report["records"]})
                    temporary = state_path.with_suffix(".tmp")
                    write_json(temporary, ledger)
                    os.replace(temporary, state_path)
            return report, folder
    except Timeout:
        raise DataError("En henting pågår allerede. Prøv igjen når den er ferdig.") from None
