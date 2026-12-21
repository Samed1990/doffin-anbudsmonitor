"""En kjøring fra søk til lokal rapport. Bare CLI kan be om e-post."""
import os
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from filelock import FileLock, Timeout

from .api import AccessError, DataError, Doffin
from .core import ACTIVE, OSLO, PLANNED, ROOT, read_json, worth_downloading, write_json
from .notices import build_notice
from .wordlist import word_matches


CACHE_SECONDS = 6 * 3600


def _ignore(*args, **kwargs):
    pass


def _cached_xml(cache, notice_id):
    if cache is None:
        return None
    path = cache / f"{notice_id}.xml"
    try:
        if time.time() - path.stat().st_mtime <= CACHE_SECONDS:
            return path.read_bytes()
    except OSError:
        pass
    return None


def _store_xml(cache, notice_id, xml):
    if cache is None:
        return
    try:
        cache.mkdir(parents=True, exist_ok=True)
        temporary = cache / f"{notice_id}.tmp"
        temporary.write_bytes(xml)
        os.replace(temporary, cache / f"{notice_id}.xml")
    except OSError:
        pass


def _prune(cache):
    if cache is None:
        return
    try:
        for path in cache.glob("*.xml"):
            if time.time() - path.stat().st_mtime > CACHE_SECONDS:
                path.unlink()
    except OSError:
        pass


def collect(client, start, end, focus, at, raw, rules, delivered=(), progress=None, cache=None):
    """Hent og filtrer. `progress(tekst, ferdig, totalt, venter)` får løpende status.

    `cache` er en mappe med nylig nedlastede og godkjente XML-filer. Doffin tillater få
    nedlastinger per minutt, så gjenbruk er den største tidsbesparelsen ved nye forsøk."""
    report = progress or _ignore
    state = {"text": "Starter henting …", "done": None, "total": None}

    def step(text, done=None, total=None):
        state.update(text=text, done=done, total=total)
        report(text, done, total, None)

    client.on_wait = lambda seconds: report(state["text"], state["done"], state["total"], seconds)
    _prune(cache)
    errors, records, hits = [], [], {}
    day, days = start, (end - start).days + 1
    while day <= end:
        step(f"Henter søkeresultater for {day.isoformat()} ({(day - start).days + 1} av {days}) …")
        try:
            hits.update(client.search(day, raw, errors))
        except AccessError:
            raise
        except DataError as exc:
            errors.append(f"{day}: {exc}")
        day += timedelta(days=1)
    step(f"Hentet {len(hits)} kunngjøringer. Sjekker CPV-koder og ordliste …")
    candidates = []
    publication_times = {}
    for notice_id, hit in hits.items():
        try:
            if not hit.get("publicationDate"):
                raise DataError("Publiseringsdato mangler.")
            stamp = datetime.fromisoformat(hit["publicationDate"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=OSLO)
            published = stamp.astimezone(OSLO).date()
            if not start <= published <= end:
                raise DataError("Publiseringsdato utenfor søkeperioden.")
            if stamp > at or notice_id in delivered:
                continue
            words = word_matches([hit, *(hit.get("lots") or [])], "heading", "description")
            codes = hit.get("cpvCodes")
            if not words and codes and not worth_downloading(codes, rules):
                continue
            publication_times[notice_id] = stamp.timestamp()
            candidates.append((notice_id, hit, published, words))
        except (ValueError, TypeError, AttributeError, KeyError, DataError) as exc:
            reason = str(exc) if isinstance(exc, DataError) else "Ukjent dato eller feltformat."
            errors.append(f"{notice_id}: {reason}")
    total = len(candidates)
    for number, (notice_id, hit, published, words) in enumerate(candidates, 1):
        step(f"{total} mulige treff av {len(hits)}. Laster ned og sjekker detaljer {number} av {total}"
             f" · {len(records)} relevante så langt …", number - 1, total)
        try:
            xml = _cached_xml(cache, notice_id)
            reused = xml is not None
            try:
                if not reused:
                    xml = client.detail(notice_id)
                (raw / f"{notice_id}.xml").write_bytes(xml)
                record = build_notice(hit, xml, rules, at, published, words)
                if not reused:
                    _store_xml(cache, notice_id, xml)
            except AccessError:
                raise
            except DataError as exc:
                errors.append(f"{notice_id}: {exc}")
                record = build_notice(hit, None, rules, at, published, words)
            if record:
                record["period"] = "Etterslep" if published < focus else "Rapportperiode"
                records.append(record)
        except AccessError:
            raise
        except (ValueError, TypeError, AttributeError, KeyError, DataError) as exc:
            reason = str(exc) if isinstance(exc, DataError) else "Ukjent dato eller feltformat."
            errors.append(f"{notice_id}: {reason}")
    step(f"Sorterer {len(records)} relevante kunngjøringer …", total, total)
    # Nyeste først uansett treffgrunnlag. Ved lik tid brukes Doffin-ID.
    records.sort(key=lambda row: (publication_times[row["id"]], row["id"]), reverse=True)
    current = [r for r in records if r["period"] != "Etterslep"]
    counts = Counter(category for r in records for category in r["categories"])
    both = sum(bool(r["matches"] and r["words"]) for r in records)
    extra = sum(not r["matches"] for r in records)
    match_summary = (f"Søkt med både CPV-koder og ordliste. {len(records) - extra} CPV-treff, "
                     f"hvorav {both} også traff ordlisten. {extra} ekstra treff fra ordlisten.")
    return dict(start=start.isoformat(), end=end.isoformat(), focus=focus.isoformat(),
                match_summary=match_summary,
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


def run(start=None, end=None, *, send=False, catch_up=True, work=None, client=None, at=None,
        progress=None, cache=None, once_per_day=False):
    from .mail import send_report
    from .reports import export

    report_progress = progress or _ignore
    work = Path(work) if work else data_directory()
    settings = read_json(ROOT / "config/settings.json")
    rules = read_json(ROOT / "config/cpv_codes.json")
    at = (at or datetime.now(OSLO)).astimezone(OSLO)
    automatic_period = start is None and end is None
    if once_per_day and (not send or not automatic_period):
        raise DataError("Daglig levering krever --send uten valgte datoer.")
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
            if once_per_day and ledger.get("sent_on", ledger["last"]) == end.isoformat():
                return None, None
            start = focus
            if automatic_period and catch_up:
                window = settings["catch_up_days"]
                if type(window) is not int or window not in (0, 1):
                    raise DataError("catch_up_days må være 0 (i dag) eller 1 (i går og i dag).")
                start = focus - timedelta(days=window)
            own_client = client is None
            client = client or Doffin(os.getenv("DOFFIN_API_KEY"))
            folder = work / "output" / (at.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
            raw = folder / "originaler"
            raw.mkdir(parents=True)
            try:
                delivered = ledger["seen"] if send and automatic_period else ()
                report = collect(client, start, end, focus, at, raw, rules, delivered, progress, cache)
            finally:
                if own_client:
                    client.session.close()
            report_progress("Klargjør rapporten (HTML, Excel, CSV og JSON) …", None, None, None)
            export(report, folder)
            if send:
                report_progress("Sender rapporten på e-post …", None, None, None)
                send_report(report, folder, settings)
                if automatic_period:
                    ledger["sent_on"] = end.isoformat()
                    if report["complete"]:
                        ledger["last"] = end.isoformat()
                        ledger["seen"].update({r["id"]: r["published"] for r in report["records"]})
                    temporary = state_path.with_suffix(".tmp")
                    write_json(temporary, ledger)
                    os.replace(temporary, state_path)
            return report, folder
    except Timeout:
        raise DataError("En henting pågår allerede. Prøv igjen når den er ferdig.") from None
