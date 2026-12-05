import json
from datetime import date, timedelta
from unittest.mock import patch

import pytest

import app as web
from monitor.api import DataError, Doffin


@pytest.fixture
def browser(monkeypatch, tmp_path):
    monkeypatch.setattr(web, "data_directory", lambda: tmp_path)
    monkeypatch.setenv("DOFFIN_API_KEY", "syntetisk")
    return web.app.test_client()


def test_archive_search_and_paging(browser):
    hit = {"id": "2018-123456", "heading": "Historisk kontrakt", "description": "Utvidelse <test>",
           "buyer": [{"name": "Eksempelvik kommune"}], "publicationDate": "2018-03-09"}
    response = json.dumps({"hits": [hit, hit], "numHitsTotal": 101, "numHitsAccessible": 101}).encode()
    with patch.object(Doffin, "get", return_value=response) as api:
        html = browser.get("/sok", query_string={"q": "  telling av sykler  "}).get_data(as_text=True)
        api.assert_called_once_with("/search", {"searchString": "telling av sykler", "page": 1,
                                               "numHitsPerPage": 100, "sortBy": "PUBLICATION_DATE_DESC"})
        assert html.count("https://www.doffin.no/notices/2018-123456") == 1
        assert "09.03.2018" in html and "Utvidelse &lt;test&gt;" in html and 'rel="next"' in html
        assert "Havbruk" in html and 'value="landbaserte oppdrettsanlegg"' in html
        assert 'form="clear-search"' in html and 'id="clear-search" action="/"' in html
        html = browser.get("/sok?q=sykkel&page=2").get_data(as_text=True)
        assert api.call_args.args[1]["page"] == 2
        assert 'rel="prev"' in html and 'rel="next"' not in html


def test_large_archive_can_be_partitioned():
    client = Doffin("syntetisk")
    data = b'{"hits": [], "numHitsTotal": 1800, "numHitsAccessible": 1000}'
    start, end = date(2018, 1, 1), date(2018, 12, 31)
    with patch.object(client, "get", return_value=data) as api:
        for first, last in [(None, None), (None, end), (start, None), (start, end)]:
            result = client.search_text("anlegg", 1, first, last)
            left, right = result["periods"]
            assert left[0] == first and right[1] == last
            assert left[1] + timedelta(days=1) == right[0]
            assert result["pages"] == 10
        assert api.call_args.args[1]["issueDateFrom"] == "2018-01-01"
        assert api.call_args.args[1]["issueDateTo"] == "2018-12-31"
        assert not client.search_text("anlegg", 1, start, start)["periods"]
    client.session.close()


def test_empty_invalid_and_failed_search(browser):
    with patch.object(Doffin, "get", return_value=b'{"hits":[],"numHitsTotal":0}') as api:
        assert browser.get("/sok?q=%20").status_code == 302
        assert browser.get("/sok?q=ventil&page=0").status_code == 400
        assert browser.get("/sok?q=ventil&fra=ugyldig").status_code == 400
        api.assert_not_called()
        assert "Ingen kunngjøringer" in browser.get("/sok?q=ukjent").get_data(as_text=True)
        api.side_effect = DataError("Doffin svarte med HTTP 429.")
        failed = browser.get("/sok?q=ukjent")
        assert failed.status_code == 503 and b"HTTP 429" in failed.data
