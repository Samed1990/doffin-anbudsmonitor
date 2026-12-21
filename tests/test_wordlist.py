import csv
import json
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from openpyxl import load_workbook

import app as web
from monitor.core import OSLO, ROOT
from monitor.demo import ExampleClient, SAMPLE_DAY, sample_xml
from monitor.service import run
from monitor.wordlist import CORRECTIONS, word_matches


def test_wordlist_import_and_boundaries():
    words = (ROOT / "config/ordliste.txt").read_text(encoding="utf-8").splitlines()
    assert len(set(words)) == len(words) == 554
    assert CORRECTIONS.keys() <= set(words)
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


def test_original_and_corrected_spellings_count_once():
    for original, corrected in CORRECTIONS.items():
        for heading in (original, corrected, f"{original} og {corrected}"):
            found = word_matches([{"heading": heading}], "heading", "description")
            assert found.count(corrected) == 1
            assert original not in found
    assert word_matches([{"heading": "Kjeler til sentralvarmeanlegg"}], "heading", "description") == [
        "Kjeler", "Kjeler til sentralvarmeanlegg"
    ]
    assert not word_matches([{"heading": "Kjeller"}], "heading", "description")
    assert "sprinkleranlegg" in web.SEARCH_TERMS["Sprinkler"]


def test_date_only_uses_descending_id_across_match_types(tmp_path):
    client = ExampleClient()
    hits = {}
    for number, heading, cpv in [
        (100002, "Solcellemoduler", "72000000"),
        (100001, "Vedlikehold langs E6", "34928100"),
        (100003, "Nye autovern", "34928100"),
    ]:
        key = f"2026-{number}"
        hits[key] = dict(id=key, heading=heading, cpvCodes=[cpv], publicationDate=SAMPLE_DAY.isoformat())
    with patch.object(client, "search", return_value=hits), patch.object(
        client, "detail", side_effect=lambda key: sample_xml(hits[key]["cpvCodes"][0])
    ):
        report, _ = run(SAMPLE_DAY, work=tmp_path, at=datetime(2026, 3, 9, tzinfo=OSLO), client=client)
    assert [row["id"] for row in report["records"]] == ["2026-100003", "2026-100002", "2026-100001"]
    assert report["records"][1]["source"] == "Ordliste"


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
    # Ordlistetreffet er ti minutter nyere enn kombinasjonstreffet i norsk tid.
    hits["2026-100001"].update(publicationDate="2026-03-09T07:00:00Z", status="AWARDED")
    hits["2026-100002"]["publicationDate"] = "2026-03-09T07:50:00+01:00"
    hits["2026-100003"]["publicationDate"] = (SAMPLE_DAY - timedelta(days=1)).isoformat()
    hits = dict(reversed(hits.items()))
    client = ExampleClient()
    # Samme ID i begge dagsresultatene skal gi én oppføring og én nedlasting.
    with patch.object(client, "search", return_value=hits), patch.object(
        client, "detail", side_effect=lambda key: sample_xml(hits[key]["cpvCodes"][0])
    ) as detail, patch("monitor.mail.deliver") as deliver:
        report, folder = run(work=tmp_path, at=at, client=client, send=True, once_per_day=True)
        message = deliver.call_args.args[0]
        assert detail.call_count == 3
        assert report["complete"] and report["relevant"] == 2 and report["catchup"] == 1
        assert [r["id"] for r in report["records"]] == ["2026-100001", "2026-100002", "2026-100003"]
        assert report["records"][1]["words"] == ["Autovern", "Vann"]
        assert report["records"][0]["codes"] == []
        assert report["records"][0]["words"] == ["Sjøledning"]
        assert run(work=tmp_path, at=at, client=client, send=True, once_per_day=True) == (None, None)
        deliver.assert_called_once()
    page = web.app.test_client().get(f"/rapport/{folder.name}").get_data(as_text=True)
    html = (folder / "rapport.html").read_text(encoding="utf-8")
    for content in [page.split("</table>")[0], html.split("</table>")[0], message.get_body(("html",)).get_content(),
                    message.get_body(("plain",)).get_content()]:
        assert "Treff på både CPV-kode og ordliste" in content
        assert "Ordliste" in content and "Sjøledning" in content
        assert "Lisenskjøp" not in content
        assert content.count("https://www.doffin.no/notices/2026-100002") == 1
        assert content.index("Nytt kontor") < content.index("Nye autovern") < content.index("Vedlikehold langs E6")
    titles = ["Nytt kontor", "Nye autovern", "Vedlikehold langs E6"]
    with (folder / "rapport.csv").open(encoding="utf-8-sig", newline="") as file:
        assert [row[1] for row in list(csv.reader(file, delimiter=";"))[1:]] == titles
    book = load_workbook(folder / "rapport.xlsx")
    assert [cell.value for cell in book["Oversikt"]["B"][1:]] == titles
    assert book["Oversikt"]["M2"].value == "Ordliste"
    assert book["Oversikt"]["N2"].value == "Sjøledning"
    # En lagret rapport kan fortsatt ha den gamle grupperingen.
    path = folder / "rapport.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [r["title"] for r in saved["records"]] == titles
    saved["records"].insert(0, saved["records"].pop())
    path.write_text(json.dumps(saved), encoding="utf-8")
    page = web.app.test_client().get(f"/rapport/{folder.name}").get_data(as_text=True)
    assert page.index("Nytt kontor") < page.index("Vedlikehold langs E6")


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
