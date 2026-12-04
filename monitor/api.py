"""Nettverksgrensen. Bruker bare Doffins faste vert og følger ingen omdirigering."""
import json
import re
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://api.doffin.no/public/v2"
NOTICE_ID = re.compile(r"[0-9]{4}-[0-9]{5,8}")


class DataError(Exception):
    """Feiltekst som kan vises uten å røpe nøkler eller responsinnhold."""


class AccessError(DataError):
    pass


class Doffin:
    def __init__(self, key):
        if not key:
            raise AccessError("Doffin-nøkkel mangler. Sett DOFFIN_API_KEY og start programmet på nytt.")
        self.session = requests.Session()
        self.session.headers["Ocp-Apim-Subscription-Key"] = key
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, *range(500, 600)],
                      allowed_methods={"GET"}, respect_retry_after_header=True, raise_on_status=False)
        self.session.mount(BASE + "/", HTTPAdapter(max_retries=retry))

    def get(self, path, params=None):
        time.sleep(0.25)
        try:
            response = self.session.get(BASE + path, params=params, timeout=(8, 35),
                                        headers={"Accept": "application/json" if params else "*/*"},
                                        allow_redirects=False)
        except requests.RequestException:
            raise DataError("Nettverksfeil eller tidsavbrudd hos Doffin.") from None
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
                obj = json.loads(data, strict=False)
                rows = obj["hits"]
                count = obj["numHitsTotal"]
                limit = obj.get("numHitsAccessible", count)
                if not isinstance(rows, list) or not all(type(n) is int and n >= 0 for n in (count, limit)):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                errors.append(f"{day}, side {page}: Ukjent format i søkeresultatet.")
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

    def detail(self, notice_id):
        if not NOTICE_ID.fullmatch(notice_id):
            raise DataError("Ugyldig Doffin-ID.")
        return self.get("/download/" + notice_id)
