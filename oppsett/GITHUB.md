# Sett opp GitHub selv fra PC-en

Planen er mandag–søndag kl. **08.15 i Europe/Oslo**, med et nytt forsøk kl. **08.47**. Begge følger norsk sommer- og vintertid. Du oppretter repoet og gjennomfører hver kommando selv. Malen ligger i denne mappen for at du skal velge når den tas i bruk.

## 1. Opprett repoet

Logg inn på GitHub og velg **New repository**. Gi det for eksempel navnet `doffin-anbudsmonitor`. Opprett et tomt repo uten automatisk README, lisens eller gitignore. Velg synlighet med tanke på at kildekoden og CPV-profilene blir synlige i et offentlig repo. Kopier repoets HTTPS-adresse fra GitHub.

Åpne PowerShell **i mappen `semester prosjekt`**, slik at de andre semesterfagene ligger utenfor repoet. Kontroller plasseringen og initier Git.

```powershell
Get-Location
git init -b main
git rev-parse --show-toplevel
```

Den siste kommandoen skal vise selve prosjektmappen.

## 2. Legg workflowen på plass og kontroller filene

```powershell
New-Item -ItemType Directory -Force .github/workflows
Copy-Item oppsett/tender-monitor.yml .github/workflows/tender-monitor.yml
git add .
git status --short
git diff --cached --stat
git check-ignore CPV.docx .env .venv output state
```

Kontroller at de to rapportfilene HTML og XLSX under `eksempel/` er syntetiske. Det samme gjelder øvrige filer under `eksempel/`. Listen over staged filer skal inneholde `.env.example`, kildekode, CPV-konfigurasjon og workflow. Den private Word-filen, ekte rapporter, `.env`, Python-miljøet og leveringshistorikken skal være utelatt. Dersom du ser en sensitiv fil, stopp før commit, ta den ut med `git rm --cached -- FILNAVN` og legg mønsteret i `.gitignore`. Bruk den faktiske filstien for FILNAVN.

## 3. Publiser koden

Erstatt `DIN-HTTPS-ADRESSE` med adressen til det tomme repoet du opprettet.

```powershell
git commit -m "Legg til Doffin-monitor med manuell arbeidsflate"
git remote add origin DIN-HTTPS-ADRESSE
git push -u origin main
```

Hvis Git ber om navn og e-post før commit, sett ønsket forfatteridentitet for dette repoet med `git config user.name` og `git config user.email` etterfulgt av verdien i anførselstegn. GitHubs noreply-adresse fra kontoinnstillingene passer hvis committene skal være offentlige. Git-pålogging skjer normalt via nettleseren.

## 4. Gjør en første prøve uten e-post

På GitHub åpner du **Settings → Secrets and variables → Actions → Secrets → New repository secret**. Legg inn `DOFFIN_API_KEY`. Åpne deretter **Actions → Doffin anbudsmonitor → Run workflow**, velg `main` og la valget for e-post stå avslått. Hvis repoet ber om å aktivere Actions, gjør du det i Actions-fanen.

Åpne kjøringen og les steget «Hent rapport uten e-post». Der ser du antall treff og avvik. En vellykket dry-run krever kun Doffin-nøkkelen. De faktiske rapportfilene ligger på den midlertidige runneren til jobben avsluttes. Bruk Flask lokalt for å undersøke rapportene i nettleseren. Sett opp mottakere og tilganger før den første planlagte kjøringen.

## 5. Aktiver levering når du er klar

Opprett følgende ekstra repository **Secrets**.

| Secret | Verdi |
| --- | --- |
| `GMAIL_OAUTH` | Privat OAuth-konfigurasjon. Opprettes av [Gmail-oppsettet](GMAIL.md) etter godkjenning i nettleseren. |
| `EMAIL_FROM` | Godkjent avsenderadresse |
| `EMAIL_TO` | Mottakeradresse, for eksempel en jobbadresse i Outlook |
| `STATE_PASSWORD` | Et eget langt, tilfeldig passord fra passordbehandleren til kryptering av leveringshistorikken. Behold samme verdi mellom kjøringer. |

Den aktive workflowen sender ved neste planlagte kjøring. Velg **Run workflow** med e-post avkrysset og tomme datoer for å hente inn en manglende dagslevering. Hovedkjøringen, reserven og manuell ettersending sjekker samme kvittering for norsk kalenderdato. En eksplisitt datoperiode kan sendes på nytt. Pause tidsplanen med **Actions → Doffin anbudsmonitor → Disable workflow**.

## Hvordan historikk og tilgang fungerer

Workflowen bruker en standard Ubuntu-runner, tillater én kjøring om gangen og gir GitHub-tokenet lesetilgang til kode. Den aksepterer tidsplan og manuell start på standardgrenen. Den laster ikke opp rapporter eller råfiler som Actions-artifacts. Verdier fra e-postoppsettet er tilgjengelige bare i sendesteget. Begrens hvem som får endre standardgrenen, Python-avhengigheter og workflowen.

Bare den krypterte filen `delivery.gpg` lagres i Actions-cache mellom vellykkede leveringer. En ny runner henter siste tilgjengelige kopi og dekrypterer den. Den inneholder også datoen Gmail sist bekreftet en standardrapport. Testene kjøres i en separat workflow ved push og pull request. Rapporter, e-postadresser og nøkkelen inngår ikke i cachen. Hvis cachen er borte, bruker neste kjøring det lokale etterslepsvinduet i innstillingene. Det kan gi gjentatte meldinger eller et hull etter lang nedetid. En skadet cache eller feil krypteringspassord stopper sendingen før ny historikk skrives. GitHub kan rydde ubrukte cacher etter sju dager. Planlagte kjøringer kan bli forsinket, og et offentlig repo kan få tidsplanen deaktivert etter 60 dager uten aktivitet. [GitHubs cachegrenser](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) · [GitHubs tidsplaner](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Standard GitHub-hosted runners er gratis for offentlige repoer. Private repoer bruker kontoens inkluderte kvote. Oppsettet bruker ingen eksternt betalt e-post-, lagrings- eller KI-tjeneste. [GitHubs dokumentasjon om kostnader](https://docs.github.com/en/actions/concepts/billing-and-usage)
