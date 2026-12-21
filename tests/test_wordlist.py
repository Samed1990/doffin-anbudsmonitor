from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from openpyxl import load_workbook

import app as web
from monitor.core import OSLO, ROOT
from monitor.demo import ExampleClient, SAMPLE_DAY, sample_xml
from monitor.service import run
from monitor.wordlist import word_matches


def test_wordlist_import_and_boundaries():
    words = (ROOT / "config/ordliste.txt").read_text(encoding="utf-8").splitlines()
    assert len(set(words)) == len(words) == 554
    original = ROOT / "CPV - KUN ORDLISTE.docx"
    if original.exists():
        from import_cpv import read_wordlist
        assert read_wordlist(original) == words
    sections = [
        {"heading": "VA-installasjoner, PE og pe", "description": "Telling av\nsykler"},
        {"heading": "personell og skape", "description": "ting av ulik størrelse"},
        {"heading": "Telling av", "description": "sykler"},
    ]
    assert word_matches(sections, "heading", "description") == ["VA installasjoner", "PE", "telling av sykler"]
    assert not word_matches(sections[1:], "heading", "description")


def test_combined_report_and_delivery(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "data_directory", lambda: tmp_path)
    monkeypatch.setenv("EMAIL_FROM", "sender@example.invalid")
    monkeypatch.setenv("EMAIL_TO", "recipient@example.invalid")
    at = datetime(2026, 3, 9, 8, 15, tzinfo=OSLO)
    hits = {
        "2026-100001": dict(heading="Nytt kontor", cpvCodes=["72000000"],
                            lots=[{"description": "Sjøledning ved kai"}]),
        "2026-100002": dict(heading="Nye autovern", description="Autovern og vann",
                            cpvCodes=["34928100"]),
        "2026-100003": dict(heading="Vedlikehold langs E6", cpvCodes=["34928100"]),
        "2026-100004": dict(heading="Lisenskjøp", cpvCodes=["72000000"]),
    }
    for key, hit in hits.items():
        hit.update(id=key, publicationDate=SAMPLE_DAY.isoformat(), type="COMPETITION", status="ACTIVE")
    hits["2026-100003"]["publicationDate"] = (SAMPLE_DAY - timedelta(days=1)).isoformat()
    client = ExampleClient()
    # Samme ID i begge dagsresultatene skal gi én oppføring og én nedlasting.
    with patch.object(client, "search", return_value=hits), patch.object(
        client, "detail", side_effect=lambda key: sample_xml(hits[key]["cpvCodes"][0])
    ) as detail, patch("monitor.mail.deliver") as deliver:
        report, folder = run(work=tmp_path, at=at, client=client, send=True, once_per_day=True)
        message = deliver.call_args.args[0]
        assert detail.call_count == 3
        assert report["complete"] and report["relevant"] == 2 and report["catchup"] == 1
        assert [r["id"] for r in report["records"]] == ["2026-100002", "2026-100003", "2026-100001"]
        assert report["records"][0]["words"] == ["Autovern", "Vann"]
        assert report["records"][-1]["codes"] == []
        assert report["records"][-1]["words"] == ["Sjøledning"]
        assert run(work=tmp_path, at=at, client=client, send=True, once_per_day=True) == (None, None)
        deliver.assert_called_once()
    page = web.app.test_client().get(f"/rapport/{folder.name}").get_data(as_text=True)
    for content in [page.split("</table>")[0], message.get_body(("html",)).get_content(),
                    message.get_body(("plain",)).get_content()]:
        assert "Treff på både CPV-kode og ordliste" in content
        assert "Ordliste" in content and "Sjøledning" in content
        assert "Lisenskjøp" not in content
        assert content.count("https://www.doffin.no/notices/2026-100002") == 1
        assert content.index("Vedlikehold langs E6") < content.index("Nytt kontor")
    book = load_workbook(folder / "rapport.xlsx")
    assert book["Oversikt"]["M4"].value == "Ordliste"
    assert book["Oversikt"]["N4"].value == "Sjøledning"


@pytest.mark.parametrize("xml", [sample_xml("33600000"), b"<invalid"])
def test_word_survives_rejected_main_cpv_or_failed_xml(tmp_path, xml):
    client = ExampleClient()
    hit = dict(id="2026-123456", heading="Beredskap", cpvCodes=["42122000"],
               publicationDate=SAMPLE_DAY.isoformat())
    with patch.object(client, "search", return_value={hit["id"]: hit}), patch.object(client, "detail", return_value=xml):
        report, _ = run(SAMPLE_DAY, work=tmp_path, at=datetime(2026, 3, 9, tzinfo=OSLO), client=client)
    row, = report["records"]
    assert row["words"] == ["Beredskap"]
    if report["complete"]:
        assert not row["matches"] and row["source"] == "Ordliste"
