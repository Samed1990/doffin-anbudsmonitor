import json
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import MagicMock, patch

import pytest
from openpyxl import load_workbook

from monitor.api import AccessError, DataError, Doffin
from monitor.core import ACTIVE, OSLO, ROOT, classify, cpv, find_matches, fits_main_cpv, local_date, read_json
from monitor.demo import ExampleClient, SAMPLE_DAY, generate, sample_xml
from monitor.mail import build_message, send_report
from monitor.notices import parse_xml
from monitor.reports import export
from monitor.service import collect, run

RULES = read_json(ROOT/"config/cpv_codes.json")
AT = datetime(2026, 3, 9, 8, 15, tzinfo=OSLO)


def test_word_config():
    path = ROOT/"CPV.docx"
    if path.exists():
        from import_cpv import read_rules, read_search_terms
        assert read_rules(path) == RULES
        assert read_search_terms(path, RULES) == read_json(ROOT/"config/search_terms.json")
    unique = set().union(*RULES["exact"].values(), RULES["subcategories"])
    assert len(unique) == 416 and "09320000" in unique
    assert len(RULES["subcategories"]) == 4


def test_cpv_levels_and_exclusions():
    assert cpv(" 09320000-8 ") == "09320000"
    assert not cpv("123")
    rules = {"exact":{"VA":{"44161200":"Vannledning"}}, "subcategories":{}, "prefixes":{"45":"Bygg"}, "exclude":["452"]}
    matches = find_matches([("LOT-1","Sekundær CPV","44161200"),("Hovedkontrakt","Hoved-CPV","45300000"),
                            ("LOT-2","Hoved-CPV","45200000")], rules, "")
    assert [(m["scope"],m["category"]) for m in matches] == [("LOT-1","VA"),("Hovedkontrakt","Bygg")]
    candidate = [("LOT-2","Hoved-CPV","42659999")]
    assert find_matches(candidate, RULES, "Oppdrett")
    assert "festemidler" in find_matches(candidate, RULES, "Festemidler")[0]["reason"]


@pytest.mark.parametrize("main,secondary,expected", [
    ("33000000", "42122000", False),   # Insulinpumper: pumpekode, men medisinsk hovedkode
    ("15300000", "41000000", False),   # Næringsmidler: paraplykode for vann
    ("72000000", "48100000", False),   # Programvare
    ("63712200", "45233300", True),    # Drift av veg: byggekode avgjør
    ("90911000", "90000000", True),    # Renhold: paraplykoden i samme divisjon som hoved-CPV
    ("71310000", "90000000", False),   # Rådgivning med bare paraplykoden
])
def test_main_cpv_must_fit(main, secondary, expected):
    locations = [("Hovedkontrakt", "Hoved-CPV", main), ("Hovedkontrakt", "Sekundær CPV", secondary)]
    matches = find_matches(locations, RULES, "")
    assert matches and fits_main_cpv(locations, matches, RULES) is expected


@pytest.mark.parametrize("xml", [b"<notclosed", b"<html/>", b'<!DOCTYPE a [<!ENTITY x "test">]><a>&x;</a>'])
def test_invalid_xml(xml):
    with pytest.raises(DataError):
        parse_xml(xml)


def test_namespace_and_secondary():
    xml = sample_xml("44161200").replace(b"MainCommodityClassification", b"AdditionalCommodityClassification")
    _, lots, locations, _ = parse_xml(xml)
    assert lots[0]["Sted"] == "Eksempelvik"
    assert locations == [("LOT-0001", "Sekundær CPV", "44161200")]


@pytest.mark.parametrize("status,kind,expected", [
    ("ACTIVE","COMPETITION",ACTIVE),("EXPIRED","COMPETITION","Utgått"),("ACTIVE","RESULT","Resultat / tildeling"),
    ("CANCELLED","COMPETITION","Avlyst"),(None,"ANNOUNCEMENT_OF_INTENT","Intensjonskunngjøring"),
    (None,"NOT_KNOWN","Uavklart status"),(None,"PLANNING","Planlagt anskaffelse")])
def test_status(status,kind,expected):
    assert classify(dict(type=kind,status=status), 5) == expected
    assert classify(dict(type="COMPETITION",status="ACTIVE"), 0, deadline_passed=True) == "Utgått"
    assert classify(dict(type="COMPETITION",status="ACTIVE"), 5, changed=True) == "Endring"


def test_oslo_dst():
    assert local_date("2026-03-29T22:30:00Z") == date(2026,3,30)
    assert local_date("2026-10-25T22:30:00Z") == date(2026,10,25)


def test_pagination_and_cap(tmp_path):
    client = Doffin("fake")
    errors = []
    def page(path, params):
        assert params["issueDateFrom"] == params["issueDateTo"] == SAMPLE_DAY.isoformat()
        start, end = (0,100) if params["page"] == 1 else (99,102)
        return json.dumps({"hits":[{"id":f"2026-{100000+i}"} for i in range(start,end)],
                           "numHitsTotal":104,"numHitsAccessible":103}).encode()
    with patch.object(client,"get",side_effect=page):
        hits = client.search(SAMPLE_DAY,tmp_path,errors)
    assert len(hits) == 102 and errors and len(list(tmp_path.glob("*.json"))) == 2


@pytest.mark.parametrize("status,cls",[(400,DataError),(401,AccessError),(403,AccessError),(404,DataError),(503,DataError)])
def test_http(status,cls):
    client = Doffin("fake")
    with patch.object(client.session,"get",return_value=MagicMock(status_code=status)), patch("monitor.api.time.sleep"):
        with pytest.raises(cls,match=str(status)):
            client.detail("2026-123456")


def test_retry_policy():
    client = Doffin("dummy")
    retry = client.session.get_adapter("https://api.doffin.no/public/v2/search").max_retries
    assert retry.is_retry("GET",429) and retry.is_retry("GET",503)
    assert retry.get_retry_after(MagicMock(headers={"Retry-After":"10"})) == 10
    assert not retry.is_retry("GET",401)


def test_rate_limit_then_success(monkeypatch):
    import monitor.api as api
    responses = [429, 200]

    class MockDoffin(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers["Ocp-Apim-Subscription-Key"] == "syntetisk"
            self.send_response(responses.pop(0))
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(b"synthetic response")

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), MockDoffin) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setattr(api, "BASE", f"http://127.0.0.1:{server.server_port}/public/v2")
        client = Doffin("syntetisk")
        try:
            assert client.detail("2026-123456") == b"synthetic response"
            assert not responses
        finally:
            client.session.close()
            server.shutdown()
            thread.join()


def test_failed_second_page_retains_first(tmp_path):
    client = Doffin("syntetisk")
    page = json.dumps({"hits":[{"id":"2026-123456"}], "numHitsTotal":101}).encode()
    errors = []
    with patch.object(client, "get", side_effect=[page, DataError("HTTP 503")]):
        hits = client.search(SAMPLE_DAY, tmp_path, errors)
    assert "2026-123456" in hits and errors


def test_overlapping_jobs(tmp_path):
    from filelock import FileLock
    state = tmp_path / "state"
    state.mkdir()
    with FileLock(str(state / "monitor.lock")):
        with pytest.raises(DataError, match="pågår"):
            run(work=tmp_path, client=ExampleClient(), at=AT)


def test_partial_xml_and_wrong_date(tmp_path):
    client = ExampleClient()
    with patch.object(client,"detail",return_value=b"<no"):
        report = collect(client,SAMPLE_DAY,SAMPLE_DAY,SAMPLE_DAY,AT,tmp_path,RULES)
    assert not report["complete"] and len(report["records"]) == 4
    hit = {"id":"2026-123456","publicationDate":"2026-03-08"}
    with patch.object(client,"search",return_value={hit["id"]:hit}):
        report = collect(client,SAMPLE_DAY,SAMPLE_DAY,SAMPLE_DAY,AT,tmp_path,RULES)
    assert report["errors"] and not report["records"]


def test_delivery_state_and_manual_independence(tmp_path):
    client = ExampleClient()
    with patch("monitor.mail.send_report",side_effect=DataError("Gmail")):
        with pytest.raises(DataError):
            run(send=True, work=tmp_path, client=client, at=AT)
    assert not (tmp_path/"state/delivery.json").exists()
    with patch("monitor.mail.send_report"):
        report,_ = run(send=True,work=tmp_path,client=client,at=AT)
        assert report["start"] == (SAMPLE_DAY - timedelta(days=1)).isoformat()
        assert report["active"] == 2 and report["catchup"] == 1
        repeat,_ = run(send=True,work=tmp_path,client=client,at=AT)
        assert not repeat["records"]
        sunday = AT + timedelta(days=6)
        with patch.object(client, "search", wraps=client.search) as search:
            run(send=True, work=tmp_path, client=client, at=sunday)
        assert [call.args[0] for call in search.call_args_list] == [
            sunday.date() - timedelta(days=1), sunday.date()
        ]
    manual,_ = run(catch_up=False,work=tmp_path,client=client,at=AT)
    assert manual["relevant"] == 4 and manual["catchup"] == 0


@pytest.mark.parametrize("partial", [False, True])
def test_daily_reserve_uses_gmail_receipt(tmp_path, partial):
    client = ExampleClient()
    options = dict(send=True, once_per_day=True, work=tmp_path, client=client, at=AT)
    with patch.object(client, "detail", wraps=client.detail) as detail, patch("monitor.mail.send_report") as send:
        if partial:
            detail.side_effect = DataError("XML utilgjengelig")
        send.side_effect = DataError("Gmail utilgjengelig")
        with pytest.raises(DataError):
            run(**options)
        send.side_effect = None
        report, _ = run(**options)
        assert report["complete"] != partial
        ledger = read_json(tmp_path / "state/delivery.json")
        assert ledger["sent_on"] == AT.date().isoformat()
        assert bool(ledger["seen"]) != partial
        with patch.object(client, "search") as search:
            assert run(**options) == (None, None)
            search.assert_not_called()
        options["at"] = AT + timedelta(days=1)
        assert run(**options)[0] is not None
        assert send.call_count == 3


def test_reports_and_email(tmp_path,monkeypatch):
    report = generate(tmp_path)
    assert report["fetched"] == 5 and report["active"] == 2 and report["planned"] == 1
    report["records"][0]["title"] = '=2+3 <script>x</script>'
    report["records"][0]["url"] = "https://www.doffin.no/notices/" + report["records"][0]["id"]
    export(report,tmp_path)
    assert "&lt;script&gt;" in (tmp_path/"rapport.html").read_text(encoding="utf-8")
    assert "'=2+3" in (tmp_path/"rapport.csv").read_text(encoding="utf-8-sig")
    book = load_workbook(tmp_path/"rapport.xlsx")
    assert len(book.sheetnames) == 8 and book["Oversikt"]["B2"].data_type == "s"
    assert book["Oversikt"]["L2"].hyperlink and book["Oversikt"].freeze_panes == "B2"
    assert 5 == len(list((tmp_path/"originaler").glob("*.xml")))
    for var in ["EMAIL_TO","EMAIL_FROM"]:
        monkeypatch.setenv(var,"example@example.invalid")
    with patch("monitor.mail.deliver") as deliver:
        send_report(report,tmp_path,{})
        assert not list(deliver.call_args.args[0].iter_attachments())
        send_report(report,tmp_path,{"attach_xlsx":True,"attach_csv":True,"attach_json":True})
        msg = deliver.call_args.args[0]
        assert len(list(msg.iter_attachments())) == 3 and msg.get_body(("plain",))
        assert "&lt;script&gt;" in msg.get_body(("html",)).get_content()


def test_zero_only_after_success(tmp_path):
    client = ExampleClient()
    for failed in [False,True]:
        with patch.object(client,"search",side_effect=DataError("Avvik") if failed else None,return_value={}):
            report = collect(client,SAMPLE_DAY,SAMPLE_DAY,SAMPLE_DAY,AT,tmp_path,RULES)
        msg = build_message(report,tmp_path,{}, "sender@example.invalid","recipient@example.invalid")
        assert ("Ingen nye relevante" in msg.get_body(("plain",)).get_content()) == (not failed)


def test_multiple_recipients(tmp_path):
    report = collect(ExampleClient(),SAMPLE_DAY,SAMPLE_DAY,SAMPLE_DAY,AT,tmp_path,RULES)
    msg = build_message(report,tmp_path,{}, "sender@example.invalid"," a@example.invalid; b@example.invalid,")
    assert msg["To"] == "a@example.invalid, b@example.invalid"
    for bad in ["", "a@example.invalid\nBcc: x@example.invalid", "ikke-en-adresse"]:
        with pytest.raises(DataError):
            build_message(report,tmp_path,{}, "sender@example.invalid",bad)


def test_dashboard_password(monkeypatch):
    import base64
    import app as web
    client = web.app.test_client()
    monkeypatch.setattr(web, "DEPLOYED", True)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    assert client.get("/").status_code == 503 and client.get("/healthz").status_code == 200
    monkeypatch.setenv("APP_PASSWORD", "hemmelig")
    assert client.get("/").status_code == 401
    assert client.get("/sok?q=sprinkler").status_code == 401
    wrong = {"Authorization": "Basic " + base64.b64encode(b"x:feil").decode()}
    assert client.get("/", headers=wrong).status_code == 401
    right = {"Authorization": "Basic " + base64.b64encode(b"x:hemmelig").decode()}
    assert client.get("/", headers=right).status_code == 200


def test_dashboard(tmp_path,monkeypatch):
    import app as web
    monkeypatch.setattr(web,"ROOT",tmp_path)
    monkeypatch.setattr(web,"data_directory",lambda: tmp_path)
    client = web.app.test_client()
    assert "Hent anbud" in client.get("/").get_data(as_text=True)
    assert client.post("/hent").status_code == 403
    with client.session_transaction() as session:
        token = session["token"]
    with patch("app.fetch_latest",side_effect=DataError("Doffin-nøkkel mangler")):
        assert client.post("/hent",data={"token":token}).status_code == 503
    json_headers = {"Accept": "application/json"}
    with patch("app.fetch_latest", side_effect=web.FetchReplaced):
        replaced = client.post("/hent", data={"token": token}, headers=json_headers)
        assert replaced.status_code == 409 and "nyere henting" in replaced.json["error"]
    with patch("app.fetch_latest",side_effect=lambda owner, work: run(work=work,client=ExampleClient(),at=AT)[1]):
        response = client.post("/hent",data={"token":token},follow_redirects=True)
        html = response.get_data(as_text=True)
        assert response.status_code == 200 and "Treff per fagområde" in html
        assert "Søkt fra 08.03.2026 til 09.03.2026" in html
        assert "<th>Mer info</th>" in html
        for notice_id, title in [("2026-900001", "Utskifting av vannledning ved Furulia"),
                                 ("2026-900005", "Oppgradering av pumpestasjon")]:
            assert f'<td><a href="https://www.doffin.no/notices/{notice_id}">{title}</a></td>' in html
            assert f'<a href="#n-{notice_id}" aria-label="Vis detaljer for {title}">Vis detaljer</a>' in html
            assert f'<details id="n-{notice_id}">' in html
        key = response.request.path.split("/")[-1]
        with patch("app.fetch_latest", return_value=tmp_path / "output" / key):
            latest = client.post("/hent", data={"token": token}, headers=json_headers)
            assert latest.json == {"url": response.request.path}
        assert client.get(f"/last-ned/{key}/xlsx").data[:2] == b"PK"
        assert client.get(f"/last-ned/{key}/env").status_code == 404
        assert client.get("/").status_code == 200
    generate(tmp_path/"eksempel")
    assert "Eksempelvisning" in client.get("/rapport/eksempel").get_data(as_text=True)
