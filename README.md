# Anbudsmonitor for Doffin

Hent offentlige kunngjøringer med 416 godkjente CPV-koder og 554 ord og fraser. Flask-knappen henter kunngjøringer fra i dag og i går og lager en rapport på PC-en. Kommandolinjen bruker samme filter og kan i tillegg sende rapporten som e-post.

## Prøv først

Åpne PowerShell i mappen `semester prosjekt`. Python-miljøet er allerede installert på denne PC-en. Start arbeidsflaten med denne kommandoen hvis den ikke kjører.

```powershell
.\.venv\Scripts\python.exe app.py
```

Åpne **http://127.0.0.1:5000**. Velg **Åpne eksempelrapport** for å prøve tabellen, fagfordelingen, delkontraktene og nedlastingene med syntetiske data. Du kan også åpne [eksempelrapporten](eksempel/rapport.html) eller [arbeidsboken](eksempel/rapport.xlsx) direkte. Flask lytter på denne PC-en og er beregnet på lokal bruk.

På en ny PC bruker du Python 3.12 eller nyere. Opprett miljøet fra prosjektmappen én gang. På Windows fungerer `py` også når kommandoen `python` peker til Microsoft Store.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
.\.venv\Scripts\python.exe app.py
```

På Linux kan du bruke `python3 -m venv .venv` og `.venv/bin/python` i de samme kommandoene.

## Koble til Doffin

1. Abonner på **Public** i [Doffins API-portal](https://dof-notices-prod-api.developer.azure-api.net/) og hent abonnementets nøkkel.
2. Åpne `%LOCALAPPDATA%` i Filutforsker og opprett mappen `Doffin-monitor`. Kopier prosjektets `.env.example` dit og gi kopien navnet `.env`. Slå på visning av filtyper i Filutforsker, slik at filen får riktig navn.
3. Åpne kopien i en teksteditor. Fyll inn nøkkelen etter `DOFFIN_API_KEY=`. E-postoppsettet kan vente til du ønsker utsendelse. Lagre filen og start Flask på nytt dersom den allerede kjører.
4. Trykk **Hent anbud**. Appen viser antall hentede kunngjøringer, aktive og kommende anskaffelser, fagfordeling og begrunnelse for hvert treff. Trykk på tittelen i **Anskaffelse** for å åpne kunngjøringen på Doffin. Velg **Vis detaljer** i kolonnen **Mer info** for å lese beskrivelsen og se CPV-treffene i appen. Last ned rapporten via **XLSX**, **HTML**, **CSV** eller **JSON**.

Prosessens miljøvariabler har høyest prioritet, deretter kommer den lokale konfigurasjonsfilen og til slutt en eventuell `.env` i prosjektmappen. Windows bruker som standard **%LOCALAPPDATA%\Doffin-monitor** til ekte rapporter og leveringshistorikk. Det holder dem utenfor prosjektets OneDrive-mappe. På Linux er standarden prosjektmappen. Sett `DOFFIN_DATA_DIR` til en absolutt mappe for å velge en annen lagringsplass.

## Søk i Doffin

Skriv et ord eller en frase under **Anbudsoversikt** og trykk Enter eller **Søk**. Søket går direkte til Doffin og omfatter titler og beskrivelser fra alle tilgjengelige år, også kunngjøringer uten treff i prosjektets CPV-koder. **Tøm** tar deg tilbake til rapporten. Resultatene kommer som JSON, én side om gangen. Tittelen åpner Doffin, og **Vis detaljer** viser beskrivelsen.

Søkeforslagene kommer fra Word-profilene for sprinkler, havbruk, sykkeltelling, VVS, verktøy og avfall, supplert med utvalgte kodebeskrivelser for vei, anlegg, vann og avløp. Flerordsfraser beholdes samlet. Forslagene bruker vanlige ord uten profilens jokertegn og utelatelsesord. Du kan også skrive din egen tekst.

Ved brede søk viser appen totalt antall treff og Doffins grense per spørring. Velg et av datointervallene over tabellen for å bla videre i den delen av arkivet. Intervallene kan deles videre helt ned til én dag. [Beskrivelse av Doffins søkeparametere](https://github.com/sondreskarsten/doffin-collector/blob/main/docs/vignette-api-specification.md)

## Prosjektkart

| Fil eller mappe | Hva du finner der |
| --- | --- |
| `app.py` | Flask, knappen for dagens henting og nedlastinger |
| `main.py` | Kommandolinjen for manuell kjøring og senere automatisering |
| `CPV.docx`, `import_cpv.py` | Privat originaldokument og import av godkjente koder |
| `config/` | CPV-regler og valg for etterslep og e-postvedlegg |
| `monitor/api.py`, `notices.py`, `core.py` | Doffin-klient, eForms-felter, datoer, status og CPV-treff |
| `monitor/service.py` | Rekkefølgen på en kjøring, feilhåndtering og leveringshistorikk |
| `monitor/reports.py`, `mail.py`, `demo.py` | Rapportfiler, e-post og syntetisk eksempel |
| `templates/`, `static/` | HTML, lokal CSS og knappens fremdriftsindikator |
| `tests/`, `eksempel/` | Automatiske tester og ferdige eksempelrapporter |

```mermaid
flowchart LR
    UI[Flask] --> K[Henting og filtrering]
    CLI[Kommandolinje] --> K
    API[Doffin JSON og XML] --> K
    CPV[Godkjente CPV-regler] --> K
    K --> R[Rapport på PC-en]
    R --> UI
    R --> E[Gmail API ved eksplisitt sending]
    E --> M[Valgt mottaker]
```

## Hent en rapport fra PowerShell

```powershell
.\.venv\Scripts\python.exe main.py --dry-run
.\.venv\Scripts\python.exe main.py --no-catch-up --dry-run
.\.venv\Scripts\python.exe main.py --date 2026-12-04 --dry-run
.\.venv\Scripts\python.exe main.py --from-date 2026-12-01 --to-date 2026-12-04 --dry-run
```

Første kommando søker i dag og i går, slik Flask-knappen gjør. Andre kommando søker bare i dag. Med eksplisitte datoer gjelder rapportperioden du velger. Aktivitetsstatus og dager igjen vurderes ved kjøringstidspunktet. API-et gir dagens tilgjengelige versjon av historiske kunngjøringer.

**Utdata.** Hver kjøring får en egen mappe under `output/` i valgt datamappe. Der ligger `rapport.html`, `rapport.xlsx`, `rapport.csv`, `rapport.json` og `originaler/`. Originalene inneholder de mottatte JSON-sidene og nedlastede XML-dokumentene slik de kom fra API-et. Excel har åtte ark med oversikt, aktive konkurranser, planlagte anskaffelser, endringer og resultater, delkontrakter, CPV-analyse, alle datafelter og kjøringslogg. JSON og originalfilene bevarer lange tekster utover Excels cellegrense.

**Tolking.** En publisert kunngjøring kan gjelde flere fagområder. Søylediagrammet teller en kunngjøring én gang per fagområde. En tildeling, avlysning, endring eller intensjonskunngjøring får egen status. En uavklart status telles separat fra aktive konkurranser. Opplysninger på lotnivå vises på delkontrakten. Ulike frister på ulike delkontrakter kan gi tom felles frist i oversikten. Stedsnavn og NUTS-koder gjengis slik de finnes i kilden. Systemet gjetter ikke kommune, fylke, valuta eller kontraktsbeløp.

## CPV-koder og ordliste

**Hent anbud** og e-postrapporten viser alle treff i én liste med nyeste publisering øverst. Når Doffin oppgir klokkeslett, brukes det til å sortere innenfor dagen. Treff med bare dato sorteres som ved midnatt norsk tid. Ved likt tidspunkt sorteres Doffin-ID synkende. Treffgrunnlag, status og frist påvirker ikke rekkefølgen. Hver Doffin-ID telles én gang, også når både CPV og ordliste gir treff.

`config/ordliste.txt` er hentet fra `CPV - KUN ORDLISTE.docx`. Ett uttrykk per linje sammenlignes med titler og beskrivelser i Doffins søkeresultat og delkontrakter. Hele ord og sammenhengende fraser teller uavhengig av bokstavstørrelse, tegnsetting og mellomrom. For kandidater som går videre til detaljkontroll, undersøkes også navn og beskrivelser i XML.

`config/ordliste_rettelser.json` kobler opprinnelige uttrykk til rettede former. Begge skrivemåtene gir treff, men rapporten viser den rettede formen bare én gang. Dette gjelder også etter ny import av Word-filen. «Kjeler» er beholdt fordi CPV 44621220 gjelder kjeler til sentralvarmeanlegg.

`config/cpv_codes.json` er generert fra `CPV.docx`. Koder lagres som tekst, slik at eksempelvis `09320000` beholder sin første null. Fagprofiler som deler kode kan begge gi treff. Fire grunnkoder i dokumentet er uttrykkelig merket «inkluderer underkoder». Der gjelder også kodeprefikset under grunnkoden. Søkeord i den tilknyttede verktøyprofilen kan utdype treffet.

| Nøkkel | Betydning |
| --- | --- |
| `exact` | Eksakte, godkjente koder per fagområde |
| `subcategories` | Godkjente grunnkoder med underkoder |
| `prefixes` | Eventuelle nye, uttrykkelig godkjente prefikser eller hovedkategorier som prefiks → fagområde |
| `exclude` | Liste av eksakte åttesifrede koder eller kortere prefikser som skal utelukkes. En annen tillatt kode kan fortsatt inkludere kunngjøringen |

Kjør `.\.venv\Scripts\python.exe import_cpv.py` hvis originaldokumentet endres. Importen skriver CPV-konfigurasjonen på nytt. Ta vare på eventuelle manuelle regelendringer først. Ingen ytterligere kodeforslag er aktivert.

## Doffin, datoer og begrensninger

Klienten bruker `https://api.doffin.no/public/v2/search` for søk og `/download/{doffinId}` for detaljert eForms XML. Nøkkelen sendes i headeren `Ocp-Apim-Subscription-Key`. Søket bruker én kalenderdag om gangen, side 1 som første side og 100 treff per side. Klienten sammenligner unike ID-er med `numHitsTotal` og bruker `numHitsAccessible` når det er oppgitt. Todelingen mellom søk og XML gjør at sekundærkoder på en delkontrakt også kan gi treff. Separate hendelser med forskjellige Doffin-ID-er beholdes.

Publiseringsdatoen kontrolleres mot `publicationDate` i norsk tid. `issueDate` kan være avsendelsesdato og brukes ikke som erstatning. Manglende dato og treff utenfor forespurt intervall flagges. En ren kalenderdato i svaret har ingen publiseringsklokke. Da bygger dagens rapport på de treffene Doffin har gjort synlige ved henting. Rapporter markeres ufullstendige ved avkortet søk, avvik i antall, manglende detaljer eller ugyldig XML. Søket kan gi treff fra JSON alene når detaljer feiler. En påstått aktiv konkurranse uten XML vises da som uavklart.

Publiserte målinger viser en tilgjengelighetsgrense på rundt 1 000 treff per spørring og mulige dubletter på tvers av sider. Dagsvise søk reduserer problemet. Dersom én dag overskrider grensen, står avviket i rapporten. API-et kan også innføre forsinkelser eller andre grenser. Klienten bruker tidsavbrudd, en kort pause mellom kall, opptil tre forsøk etter første feil ved midlertidige feil og respekterer `Retry-After`. En vedvarende 400 eller 404 gir avvik, mens 401 eller 403 stanser kjøringen. Den eksakte daggrensen i `issueDateFrom/To` og faktisk dekningsgrad for ditt abonnement trenger en autentisert prøve. [Doffin-portalen](https://dof-notices-prod-api.developer.azure-api.net/) · [publiserte målinger og svarfelter](https://github.com/sondreskarsten/doffin-collector/blob/main/docs/vignette-api-specification.md) · [EUs eForms-eksempler](https://github.com/OP-TED/eForms-SDK/tree/develop/examples/notices)

**Etterslep.** `catch_up_days` i `config/settings.json` er 1 som standard. Standardsøket dekker i dag og i går i norsk tid, også etter et lengre opphold. Gårsdagens treff vises under «Fra tidligere dager». Bruk et eksplisitt datosøk for eldre kunngjøringer. Velg 0 for dagens dato alene.

**Leveringshistorikk.** En komplett standardkjøring med `--send` oppdaterer `state/delivery.json` først når Gmail API har returnert en meldings-ID. Filen inneholder dato og leverte Doffin-ID-er. Manuell visning, datostyrte oppslag og dry-run forskyver aldri den automatiske historikken. En lås beskytter parallelle kjøringer som deler datamappe. En ufullstendig e-post, et krasj rett etter Gmails aksept eller tap av historikken kan føre til ny levering. API-et gir ingen garanti for nøyaktig én levering eller plassering i mottakerens innboks.

## E-post og beskyttelse mot phishing

Avsenderen logger inn hos Google og godkjenner én tillatelse, `gmail.send`. Denne gir appen lov til å sende e-post fra kontoen. Innboksen er utenfor tillatelsen. Se [oppsett av Gmail](oppsett/GMAIL.md). Kontopassord og app-passord inngår ikke i oppsettet.

Avsenderen konfigureres i `EMAIL_FROM`. For å bytte mottaker til en Outlook-jobbpostkasse, endre `EMAIL_TO` i GitHub Actions Secrets og eventuelt i den private lokale konfigurasjonen. Flask-knappen sender ingen e-post.

Rapportens aktive eksterne lenker bygges fra validert Doffin-ID og fast Doffin-domene. Dokument- og KGV-adresser fra kunngjøringer vises som tekst i detaljene. HTML-malen escaper kildedata, XML-parseren avviser DTD-er, Excel skriver kildetekst som tekstceller, og CSV beskytter formelfelt. E-posten har ren tekst og HTML, kategoriantall og avvik. Alle vedlegg er avslått som standard. Sett eventuelt `attach_xlsx`, `attach_csv` eller `attach_json` til `true` i `config/settings.json`. Excel-rapporten kan alltid lastes ned i Flask. En vellykket kjøring uten relevante treff gir en kort statusmelding.

Hold e-postadresser, API-nøkkel, app-passord, faktiske rapporter, rådata og den originale Word-filen utenfor et offentlig repo. Word-filen inneholder navn og søkeprofiler. Også den genererte CPV-listen viser hvilke områder dere overvåker. Ved en senere manuell nettleseropplasting må du selv velge filene som skal med. En `.gitignore` gjelder Git-kommandoer.

## Tester og feilsøking

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe main.py --demo
```

Eksempelet dekker fem oppdiktede kunngjøringer. Fire ligger i rapportperioden, hvorav to er aktive og én er kommende. Den femte vises som etterslep. Testene bruker syntetiske opplysninger og simulert Gmail API. I tillegg ble parseren kontrollert mot EUs XML-eksempler for åpen konkurranse, tildeling og endring. Testresultat og omfang finnes i [TESTRESULTATER.md](TESTRESULTATER.md).

| Det du ser | Hva du kan gjøre |
| --- | --- |
| Nøkkel mangler, 401 eller 403 | Kontroller filnavn, nøkkel og abonnement på Public. Start appen på nytt etter endringer. |
| HTTP 429 eller ufullstendig rapport | Se avvik i rapporten. Prøv på nytt når Doffin er tilgjengelig. |
| En manuell henting tar lang tid | Trykk **Henter … Start på nytt**. Appen avbryter den forrige hentingen i samme nettleserøkt og viser rapporten fra den nye. |
| Gmail-feil | Sjekk at Gmail API er aktivert og at samtykket fortsatt gjelder. Ved ubekreftet levering, sjekk Sendt i Gmail før nytt forsøk. |
| Manglende sted, verdi eller frist | Åpne delkontraktene og original XML. «Ikke oppgitt» brukes når feltet ikke kan fastslås. |
| Uventet null treff | Se om innhentingen er fullført, kontroller publiseringsdato og sammenlign med CPV-kodene i en konkret kunngjøring. |
| Port 5000 i bruk | Åpne den eksisterende arbeidsflaten dersom det er denne appen. |

Kommandolinjen gir avslutningskode 0 ved fullført rapport, 2 for en generert, ufullstendig rapport og 1 ved en stoppende driftsfeil. Feil i argumentene gir også 2.

## Deploy Flask på Render

[render.yaml](render.yaml) beskriver en webtjeneste på Render. Opprett den via **New → Blueprint** og velg repoet. Fyll inn `DOFFIN_API_KEY` og `APP_PASSWORD` når Render spør. Appen krever passord (HTTP Basic, brukernavn valgfritt) og svarer 503 til `APP_PASSWORD` er satt. Gratisplanen sover ved inaktivitet og mister rapportene ved omstart. E-postutsendelsen kjører fortsatt i GitHub Actions, ikke på Render.

## Senere automatisk kjøring

Kjøringen er planlagt **hver dag kl. 08.15 norsk tid**, med reserve kl. 08.47. Når Gmail har bekreftet dagens rapport og kvitteringen er lagret, hopper senere standardkjøringer i Actions over henting og sending. Følg [GitHub-oppsettet trinn for trinn](oppsett/GITHUB.md) når du vil publisere. Den ferdige malen ligger i [oppsett/tender-monitor.yml](oppsett/tender-monitor.yml). Den blir aktiv først når du kopierer den til workflow-mappen og publiserer den. Legg inn e-posthemmelighetene før første planlagte levering. Hver kjøring bruker ny runner og gjenoppretter kryptert leveringshistorikk fra cache ved sending. Rapporter og rådata publiseres ikke. I offentlige repoer kan planlagte kjøringer deaktiveres etter 60 dager uten aktivitet. [GitHubs dokumentasjon om tidsplaner](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Lokal bruk krever PC, nettforbindelse, Doffin-tilgang og eventuelt en eksisterende e-postkonto. Programmet bruker åpne Python-biblioteker. Ingen KI-tjeneste, Premium-connector eller separat server er nødvendig. Videreutvikling kan for eksempel være en bedriftstilpasset avsender med OAuth eller flere godkjente CPV-profiler.
