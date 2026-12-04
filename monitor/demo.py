"""Syntetiske eksempeldata som går gjennom samme filter og rapportkode som en ekte kjøring."""
from datetime import date, datetime

from .core import OSLO, ROOT, read_json
from .reports import export
from .service import collect

SAMPLE_DAY = date(2026, 3, 9)
ROWS = [
    ("2026-900001", "Utskifting av vannledning ved Furulia", "Eksempelvik kommune", "44161200", "2026-03-12", "COMPETITION", "ACTIVE"),
    ("2026-900002", "Nye autovern langs fylkesveien", "Fjordgløtt fylkeskommune", "34928100", "2026-03-24", "COMPETITION", "ACTIVE"),
    ("2026-900003", "Markedsdialog om nytt ventilasjonsanlegg", "Eksempelbygg KF", "42520000", None, "ADVISORY_NOTICE", None),
    ("2026-900004", "Rammeavtale for avfallscontainere", "Nordeng renovasjon", "44613700", None, "RESULT", None),
    ("2026-900005", "Oppgradering av pumpestasjon", "Eksempelvik kommune", "45232152", "2026-03-16", "COMPETITION", "ACTIVE"),
]


def sample_xml(code):
    return f'''<ContractNotice xmlns="urn:oasis:names:specification:ubl:schema:xsd:ContractNotice-2"
      xmlns:a="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
      xmlns:b="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
      <a:ProcurementProjectLot><b:ID>LOT-0001</b:ID><a:ProcurementProject>
      <b:Name>Leveranse og montering</b:Name><a:MainCommodityClassification>
      <b:ItemClassificationCode listName="cpv">{code}</b:ItemClassificationCode>
      </a:MainCommodityClassification><a:RealizedLocation><a:Address><b:CityName>Eksempelvik</b:CityName>
      </a:Address></a:RealizedLocation></a:ProcurementProject></a:ProcurementProjectLot></ContractNotice>'''.encode()


class ExampleClient:
    def search(self, day, raw, errors):
        hits = {}
        for index, (key, title, buyer, code, deadline, kind, status) in enumerate(ROWS):
            published = "2026-03-08" if index == 4 else SAMPLE_DAY.isoformat()
            if published == day.isoformat():
                hits[key] = dict(id=key, heading=title, description="Oppdiktet anskaffelse til bruk i eksempelrapporten.",
                                 buyer=[{"name": buyer}], publicationDate=published, deadline=deadline,
                                 type=kind, status=status, cpvCodes=[code],
                                 estimatedValue={"amount": (index + 1)*850000, "currencyCode": "NOK"})
        return hits

    def detail(self, key):
        return sample_xml(next(row[3] for row in ROWS if row[0] == key))


def generate(folder):
    raw = folder / "originaler"
    raw.mkdir(parents=True, exist_ok=True)
    report = collect(ExampleClient(), date(2026, 3, 8), SAMPLE_DAY, SAMPLE_DAY,
                     datetime(2026, 3, 9, 8, 15, tzinfo=OSLO), raw, read_json(ROOT/"config/cpv_codes.json"))
    report["demo"] = True
    for row in report["records"]:
        row["url"] = ""
    export(report, folder)
    return report
