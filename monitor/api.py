"""Nettverksgrensen. Bruker bare Doffins faste vert og følger ingen omdirigering."""
import json
import re
import time
from datetime import date, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .core import local_date

BASE = "https://api.doffin.no/public/v2"
NOTICE_ID = re.compile(r"[0-9]{4}-[0-9]{5,8}")
SEARCH_PAGE_SIZE = 100
RATE_LIMIT_ATTEMPTS = 6


class DataError(Exception):
    """Feiltekst som kan vises uten å røpe nøkler eller responsinnhold."""


class AccessError(DataError):
    pass


def search_response(data):
    try:
        obj = json.loads(data, strict=False)
        rows, total = obj["hits"], obj["numHitsTotal"]
        limit = obj.get("numHitsAccessible", total)
        if not isinstance(rows, list) or not all(type(n) is int and n >= 0 for n in (total, limit)):
            raise ValueError
        return rows, total, min(total, limit)
    except (ValueError, KeyError, TypeError):
        raise DataError("Ukjent format i søkeresultatet.") from None


class Doffin:
    def __init__(self, key):
        if not key:
            raise AccessError("Doffin-nøkkel mangler. Sett DOFFIN_API_KEY og start programmet på nytt.")
        self.session = requests.Session()
        self.on_wait = None  # Kalles med antall sekunder når Doffin ber oss vente.
        self.session.headers["Ocp-Apim-Subscription-Key"] = key
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, *range(500, 600)],
                      allowed_methods={"GET"}, respect_retry_after_header=True, raise_on_status=False)
        self.session.mount(BASE + "/", HTTPAdapter(max_retries=retry))

    def get(self, path, params=None):
        for attempt in range(RATE_LIMIT_ATTEMPTS):
            time.sleep(0.25)
            try:
                response = self.session.get(BASE + path, params=params, timeout=(8, 35),
                                            headers={"Accept": "application/json" if params else "*/*"},
                                            allow_redirects=False)
            except requests.RequestException:
                raise DataError("Nettverksfeil eller tidsavbrudd hos Doffin.") from None
            if response.status_code != 429 or attempt == RATE_LIMIT_ATTEMPTS - 1:
                break
            # Doffin tillater få kall per minutt. Vent så lenge de ber om, og si fra til brukeren.
            try:
                wait = min(max(int(response.headers.get("Retry-After", 5)), 1), 60)
            except (TypeError, ValueError):
                wait = 5
            if self.on_wait:
                self.on_wait(wait)
            time.sleep(wait)
        if response.status_code in (401, 403):
            raise AccessError(f"Doffin avviste API-tilgangen (HTTP {response.status_code}).")
        if response.status_code != 200:
            raise DataError(f"Doffin svarte med HTTP {response.status_code}.")
        return response.content

    def search(self, day, raw, errors):
        hits = {}
        page = 1
        total = accessible = None
        while True:
            try:
                data = self.get("/search", {"issueDateFrom": day.isoformat(), "issueDateTo": day.isoformat(),
                                           "numHitsPerPage": 100, "page": page, "sortBy": "PUBLICATION_DATE_ASC"})
            except AccessError:
                raise
            except DataError as exc:
                errors.append(f"{day}, side {page}: {exc}")
                break
            (raw / f"{day}-side-{page}.json").write_bytes(data)
            try:
                rows, count, limit = search_response(data)
            except DataError as exc:
                errors.append(f"{day}, side {page}: {exc}")
                break
            if total is None:
                total, accessible = count, min(count, limit)
            elif count != total:
                errors.append(f"{day}: Antall treff endret seg under henting.")
            for hit in rows:
                if isinstance(hit, dict) and NOTICE_ID.fullmatch(str(hit.get("id", ""))):
                    hits[hit["id"]] = hit
                else:
                    errors.append(f"{day}: Ugyldig Doffin-ID i søkeresultatet.")
            if page * 100 >= accessible or not rows:
                break
            page += 1
        if total is not None and (len(hits) != total or accessible < total):
            errors.append(f"{day}: {len(hits)} unike av {total} forventede treff ({accessible} tilgjengelige).")
        return hits

    def search_text(self, query, page, start=None, end=None):
        params = {"searchString": query, "page": page, "numHitsPerPage": SEARCH_PAGE_SIZE,
                  "sortBy": "PUBLICATION_DATE_DESC"}
        if start:
            params["issueDateFrom"] = start.isoformat()
        if end:
            params["issueDateTo"] = end.isoformat()
        rows, total, accessible = search_response(self.get("/search", params))
        notices = {}
        for hit in rows:
            if not isinstance(hit, dict) or not isinstance(hit.get("id"), str) or not NOTICE_ID.fullmatch(hit["id"]):
                raise DataError("Ugyldig Doffin-ID i søkeresultatet.")
            try:
                published = local_date(hit.get("publicationDate"))
            except (ValueError, TypeError):
                published = None
            notices[hit["id"]] = {**hit, "publicationDate": published.isoformat() if published else None}
        # Del et avkortet søk i to sammenhengende datointervaller. Åpne grenser
        # bevares, slik at også de eldste treffene kan nås.
        periods = []
        if accessible < total and (not start or not end or start < end):
            if start:
                last = end or max(date.today(), start)
                pivot = start + (last - start) // 2
            else:
                last = end or date.today()
                pivot = date(last.year - 1, 12, 31) if last.year > 1 else date.min
            if pivot < date.max and (not end or pivot < end):
                periods = [(start, pivot), (pivot + timedelta(days=1), end)]
        return dict(rows=list(notices.values()), total=total, accessible=accessible, periods=periods,
                    pages=(accessible + SEARCH_PAGE_SIZE - 1) // SEARCH_PAGE_SIZE)

    def detail(self, notice_id):
        if not NOTICE_ID.fullmatch(notice_id):
            raise DataError("Ugyldig Doffin-ID.")
        return self.get("/download/" + notice_id)
