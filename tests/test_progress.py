from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from monitor.api import Doffin
from monitor.core import OSLO, ROOT, read_json, worth_downloading
from monitor.demo import ExampleClient, SAMPLE_DAY
from monitor import manual
from monitor.service import collect

RULES = read_json(ROOT / "config/cpv_codes.json")
AT = datetime(2026, 3, 9, 8, 15, tzinfo=OSLO)


@pytest.mark.parametrize("codes,expected", [
    (["15130000", "41000000", "03222000"], False),   # Næringsmidler: bare paraplykoden for vann
    (["72000000", "48100000", "48700000"], False),   # Programvare
    (["90911000", "90000000"], True),                # Renhold: paraplykode med kode i samme divisjon
    (["45233300", "72000000"], True),                # Byggekode avgjør
    (["33600000", "42122000"], True),                # Pumpekode i godkjent divisjon: hoved-CPV må leses i XML
    (["33600000", "55000000"], False),               # Ingen godkjente koder
])
def test_worth_downloading(codes, expected):
    assert worth_downloading(codes, RULES) is expected


def test_collect_reuses_downloads_and_reports_progress(tmp_path):
    raw, cache, steps = tmp_path / "raw", tmp_path / "cache", []
    raw.mkdir()
    client = ExampleClient()
    first = collect(client, SAMPLE_DAY, SAMPLE_DAY, SAMPLE_DAY, AT, raw, RULES, cache=cache,
                    progress=lambda *step: steps.append(step))
    assert first["records"] and any("Laster ned" in text and total for text, _, total, _ in steps)
    assert steps[0][0].startswith("Henter søkeresultater") and "Hentet" in steps[1][0]
    with patch.object(client, "detail", side_effect=AssertionError("Skulle brukt bufferen")):
        again = collect(client, SAMPLE_DAY, SAMPLE_DAY, SAMPLE_DAY, AT, raw, RULES, cache=cache)
    assert [r["id"] for r in again["records"]] == [r["id"] for r in first["records"]]


def test_unparsable_download_is_not_cached(tmp_path):
    client = ExampleClient()
    with patch.object(client, "detail", return_value=b"<no"):
        report = collect(client, SAMPLE_DAY, SAMPLE_DAY, SAMPLE_DAY, AT, tmp_path, RULES, cache=tmp_path / "cache")
    assert report["errors"] and not list((tmp_path / "cache").glob("*.xml"))


def test_rate_limit_wait_is_reported():
    client = Doffin("fake")
    waits = []
    client.on_wait = waits.append
    limited = MagicMock(status_code=429, headers={"Retry-After": "7"})
    ok = MagicMock(status_code=200, content=b"xml")
    with patch.object(client.session, "get", side_effect=[limited, ok]), patch("monitor.api.time.sleep"):
        assert client.detail("2026-123456") == b"xml"
    assert waits == [7]


def test_status_follows_active_fetch(tmp_path):
    assert manual.status("ukjent") is None
    manual._staging["min"] = tmp_path
    try:
        assert manual.status("min")["text"] == "Starter henting …"
        manual._progress_writer(tmp_path)("Laster ned 2 av 9", 1, 9, 6)
        assert manual.status("min") == dict(text="Laster ned 2 av 9", done=1, total=9, waiting=6)
    finally:
        del manual._staging["min"]


def test_status_endpoint(monkeypatch):
    import app as web
    client = web.app.test_client()
    assert client.get("/hent/status").get_json() == {"text": None}
    client.get("/")
    with patch("app.fetch_progress", return_value={"text": "Filtrerer", "done": None, "total": None, "waiting": None}):
        assert client.get("/hent/status").get_json()["text"] == "Filtrerer"
