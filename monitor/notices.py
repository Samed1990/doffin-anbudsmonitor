"""Les eForms med navnerom. Behold hver delkontrakt og dens egne opplysninger."""
from datetime import datetime
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from .api import DataError
from .core import UNKNOWN, classify, cpv, find_matches, fits_main_cpv, local_date
from .wordlist import word_matches

NS = {
    "a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "e": "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1",
    "f": "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1",
}


def joined(values):
    return " · ".join(dict.fromkeys(str(v).strip() for v in values if v is not None and str(v).strip()))


def values(node, path):
    entries = []
    for field in node.findall(path, NS):
        if field.text and field.text.strip():
            unit = field.get("currencyID") or field.get("unitCode") or ""
            entries.append((field.text.strip() + " " + unit).strip())
    return joined(entries)


PROJECT_FIELDS = {
    "Prosjektnavn": "b:Name", "Beskrivelse": "b:Description",
    "Referansenummer": "b:ID", "Kontraktstype": "b:ProcurementTypeCode",
    "Estimert verdi": "a:RequestedTenderTotal/b:EstimatedOverallContractAmount",
    "Sted": "a:RealizedLocation/a:Address/b:CityName",
    "Region": "a:RealizedLocation/a:Address/b:Region",
    "Administrativt område": "a:RealizedLocation/a:Address/b:CountrySubentity",
    "NUTS": "a:RealizedLocation/a:Address/b:CountrySubentityCode",
    "Gjennomføringssted": "a:RealizedLocation/b:Description",
    "Oppstart": "a:PlannedPeriod/b:StartDate", "Ferdigstillelse": "a:PlannedPeriod/b:EndDate",
    "Varighet": "a:PlannedPeriod/b:DurationMeasure", "Opsjoner": "a:ContractExtension/b:OptionsDescription",
}
TERM_FIELDS = {
    "Tilbudsfrist": "a:TenderingProcess/a:TenderSubmissionDeadlinePeriod/b:EndDate",
    "Klokkeslett for tilbudsfrist": "a:TenderingProcess/a:TenderSubmissionDeadlinePeriod/b:EndTime",
    "Spørsmålsfrist": "a:TenderingProcess/a:AdditionalInformationRequestPeriod/b:EndDate",
    "Klokkeslett for spørsmålsfrist": "a:TenderingProcess/a:AdditionalInformationRequestPeriod/b:EndTime",
    "Rammeavtale": "a:TenderingProcess/a:ContractingSystem/b:ContractingSystemTypeCode[@listName='framework-agreement']",
    "Maksimal rammeavtaleverdi": "a:TenderingProcess/a:FrameworkAgreement/b:EstimatedMaximumValueAmount",
    "Kvalifikasjonskrav": ".//a:TendererQualificationRequest/a:SpecificTendererRequirement/b:Description",
    "Utvelgelseskriterier": ".//e:SelectionCriteria/b:Description",
    "Tildelingskriterier": ".//a:AwardingCriterion/a:SubordinateAwardingCriterion/b:Description",
    "Dokumentlenker": ".//a:CallForTendersDocumentReference/a:Attachment/a:ExternalReference/b:URI",
    "Innleveringsportal": ".//a:TenderRecipientParty/b:EndpointID",
}


def scope_fields(scope, label, locations):
    fields = {name: values(scope, path) for name, path in TERM_FIELDS.items() if not path.startswith(".//")}
    # Søk innenfor dette nivåets vilkår, slik at én delkontrakts krav ikke tilskrives hovedkontrakten.
    terms = scope.find("a:TenderingTerms", NS)
    if terms is not None:
        for name, path in TERM_FIELDS.items():
            if path.startswith(".//"):
                fields[name] = values(terms, path)
    project = scope.find("a:ProcurementProject", NS)
    if project is not None:
        fields.update({name: values(project, path) for name, path in PROJECT_FIELDS.items()})
        for tag, kind in [("MainCommodityClassification", "Hoved-CPV"),
                          ("AdditionalCommodityClassification", "Sekundær CPV")]:
            for field in project.findall(f"a:{tag}/b:ItemClassificationCode", NS):
                if field.get("listName", "cpv").lower() == "cpv" and cpv(field.text):
                    locations.append((label, kind, cpv(field.text)))
    return fields


def parse_xml(data):
    try:
        root = ElementTree.fromstring(data, forbid_dtd=True)
    except (ParseError, DefusedXmlException):
        raise DataError("Ugyldig eller utrygt XML-dokument.") from None
    if not root.tag.startswith("{urn:oasis:names:specification:ubl:schema:xsd:"):
        raise DataError("Ukjent XML-format i kunngjøringen.")
    locations, lots = [], []
    fields = scope_fields(root, "Hovedkontrakt", locations)
    fields.update({"Prosedyretype": values(root, "a:TenderingProcess/b:ProcedureCode"),
                   "Prosedyre-ID": values(root, "b:ContractFolderID"),
                   "Faktisk kontraktsverdi": values(root, ".//e:NoticeResult/b:TotalAmount"),
                   "Maksimal verdi": values(root, ".//e:NoticeResult/f:OverallMaximumFrameworkContractsAmount"),
                   "TED-ID": values(root, ".//e:Publication/f:NoticePublicationID[@schemeName='ojs-notice-id']")})
    buyer_ids = {n.text for n in root.findall("a:ContractingParty/a:Party/a:PartyIdentification/b:ID", NS)}
    buyers = [company for company in root.findall(".//e:Organization/e:Company", NS)
              if values(company, "a:PartyIdentification/b:ID") in buyer_ids]
    for label, path in {"Oppdragsgiver": "a:PartyName/b:Name", "Organisasjonsnummer": "a:PartyLegalEntity/b:CompanyID",
                        "Kontaktperson": "a:Contact/b:Name", "E-post": "a:Contact/b:ElectronicMail",
                        "Telefon": "a:Contact/b:Telephone"}.items():
        fields[label] = joined(values(buyer, path) for buyer in buyers)
    for index, lot in enumerate(root.findall("a:ProcurementProjectLot", NS), 1):
        label = values(lot, "b:ID") or f"Delkontrakt {index}"
        lots.append({"ID": label, **scope_fields(lot, label, locations)})
    return fields, lots, locations, root.find(".//e:Changes", NS) is not None


def build_notice(hit, xml, rules, at, published, search_words):
    fields, lots, locations, changed = parse_xml(xml) if xml is not None else ({}, [], [], False)
    identified = {code for _, _, code in locations}
    for code in hit.get("cpvCodes") or []:
        if cpv(code) and cpv(code) not in identified:
            locations.append(("Søketreff – nivå ikke oppgitt", "CPV", cpv(code)))
    title = hit.get("heading") or fields.get("Prosjektnavn") or UNKNOWN
    description = hit.get("description") or fields.get("Beskrivelse") or ""
    search_lots = hit.get("lots") or []
    terms = " ".join([title, description] + [lot.get("Prosjektnavn", "") + " " + lot.get("Beskrivelse", "") for lot in lots]
                     + [str(lot.get("heading") or "") + " " + str(lot.get("description") or "") for lot in search_lots])
    matches = find_matches(locations, rules, terms)
    if matches and not fits_main_cpv(locations, matches, rules):
        matches = []
    detail_words = word_matches([fields, *lots], "Prosjektnavn", "Beskrivelse")
    words = list(dict.fromkeys(search_words + detail_words))
    if not matches and not words:
        return None
    source = "CPV-kode" if matches else "Ordliste"
    if matches and words:
        source = "Treff på både CPV-kode og ordliste"
    buyers = hit.get("buyer") or []
    amount = hit.get("estimatedValue") or {}
    estimate = (joined([amount["amount"], amount.get("currencyCode")]) if amount.get("amount") is not None
                else fields.get("Estimert verdi"))
    def deadline_of(scope):
        day, time = scope.get("Tilbudsfrist"), scope.get("Klokkeslett for tilbudsfrist")
        return day[:10] + "T" + time if day and time else day

    deadline = hit.get("deadline") or deadline_of(fields)
    lot_dates = [deadline_of(lot) for lot in lots if lot.get("Tilbudsfrist")]
    if not deadline and len(set(lot_dates)) == 1 and len(lot_dates) == len(lots):
        deadline = lot_dates[0]
    end = local_date(deadline)
    days = (end - at.date()).days if end else None
    passed = False
    if deadline and "T" in deadline:
        moment = datetime.fromisoformat(deadline)
        passed = moment.tzinfo is not None and moment <= at
    fields["Organisasjonsnummer"] = joined(b.get("organizationId") for b in buyers) or fields.get("Organisasjonsnummer")
    fields["Kunngjøringstype"] = hit.get("type")
    fields["Status fra Doffin"] = hit.get("status")
    fields["NUTS"] = joined(hit.get("locationId") or []) or fields.get("NUTS")
    fields["Tilbudsfrist fra kilden"] = deadline
    fields["Valuta"] = amount.get("currencyCode")
    fields["Hoved-CPV"] = joined(code for scope, kind, code in locations if kind == "Hoved-CPV")
    fields["Sekundære CPV-koder"] = joined(code for scope, kind, code in locations if kind == "Sekundær CPV")
    areas = [entry.get(label, "") for entry in [fields, *lots] for label in ("Sted", "Region", "Administrativt område")]
    fields["Kommune"] = joined(area for area in areas if area.lower().endswith(" kommune"))
    fields["Fylke"] = joined(area for area in areas if area.lower().endswith(" fylke"))
    for label in ("TED-ID", "Kontaktperson", "E-post", "Telefon", "Kommune", "Fylke",
                  "Referansenummer", "Faktisk kontraktsverdi", "Maksimal verdi", *PROJECT_FIELDS, *TERM_FIELDS):
        fields.setdefault(label, None)
    categories = sorted({m["category"] for m in matches})
    status = classify(hit, days, changed, passed)
    if xml is None and status == "Aktiv konkurranse":
        status = "Uavklart – XML mangler"
    return dict(id=hit["id"], title=title, description=description or UNKNOWN, source=source, words=words,
                buyer=joined(b.get("name") for b in buyers) or fields.get("Oppdragsgiver") or UNKNOWN,
                place=fields.get("Sted") or joined(lot.get("Sted") for lot in lots) or fields.get("NUTS") or UNKNOWN,
                estimate=estimate or UNKNOWN, published=published.isoformat(), deadline=end.isoformat() if end else None,
                days=days, status=status, categories=categories,
                codes=sorted({m["code"] for m in matches}), matches=matches, lots=lots, locations=locations,
                search_lots=search_lots,
                url="https://www.doffin.no/notices/" + hit["id"], fields=fields)
