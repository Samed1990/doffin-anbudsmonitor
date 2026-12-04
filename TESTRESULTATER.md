# Verifikasjon av Anbudsmonitor

Kontrollert lokalt 4. desember 2026 på Windows med Python 3.14. Testene bruker syntetiske data og en simulert SMTP-server. GitHub-malen bruker Python 3.12 på Ubuntu.

| Kontroll | Resultat |
| --- | --- |
| `python -m pytest -q` | 29 beståtte tester |
| `python -m pip check` | Installerte avhengigheter er kompatible |
| Import av Word-filen | 416 forskjellige godkjente grunnkoder, hvorav fire har underkoderegler. Den genererte konfigurasjonen ble sammenlignet med ny import |
| Søk og HTTP-feil | Paginering, duplikater, tilgjengelighetsgrense, HTTP 400/401/403/404/503, bevart delresultat ved feil på neste side og en HTTP 429 etterfulgt av vellykket nytt forsøk mot lokal testserver |
| XML og status | Navnerom, sekundær CPV på delkontrakt, avvist ugyldig XML, DTD-beskyttelse, endring, avlysning, resultat og utgått frist |
| Dato og historikk | Overgang til sommer- og vintertid, helgeetterslep, ny henting etter opphold, leveringshistorikk ved SMTP-feil, separat manuell visning og låsing ved samtidige kjøringer |
| Rapportfiler | Syntetisk eksempel med fem kunngjøringer, fire i perioden, to aktive, én kommende og ett etterslep. HTML, CSV, JSON, XLSX med åtte ark og fem XML-originaler |
| E-post | Ren tekst, HTML, dynamisk emne, XLSX og valgfrie CSV-/JSON-vedlegg. Nulltreffsmelding kontrollert ved vellykket og ufullstendig innhenting |
| Rapportbeskyttelse | HTML-escaping, beskyttet CSV og eksplisitte tekstceller i XLSX |
| Flask | Knapp, skjemabeskyttelse, feil ved manglende nøkkel, vellykket henting med testklient, rapportvisning og filnedlasting |
| Nettleser | Lokal Chrome gjenga eksempelarbeidsflaten med rapporttall, diagram og tabell. Flask-serveren svarte HTTP 200 for forsiden, eksempelvisningen og Excel-filen |
| Offisielle eForms-eksempler | Parseren kjørte mot `cn_24_open.xml`, `can_24_maximal.xml` og `change-cn_24_open_dates.xml`. Den fant henholdsvis én, tre og én delkontrakt, leste resultatverdi i tildelingen og registrerte endringen |
| Workflow-mal | YAML, hendelser, leserettighet, ukedager, kl. 08.15 og Europe/Oslo kontrollert lokalt. Malens GPG-kommandoer krypterte og gjenopprettet en syntetisk leveringshistorikk |

**Gjenstående driftsprøve.** En forespørsel til Doffins søkeendepunkt uten abonnementets nøkkel returnerte HTTP 401. Det manglet en konfigurert nøkkel til en autentisert ende-til-ende-prøve mot Doffin. Abonnementets faktiske paginering, datogrenser og publiseringsforsinkelser er derfor ikke målt her. Ingen faktisk e-post er sendt. En første live dry-run, en godkjent prøvelevering til valgt postkasse og første kjøring på GitHub gjenstår. [EUs offisielle XML-eksempler](https://github.com/OP-TED/eForms-SDK/tree/develop/examples/notices)
