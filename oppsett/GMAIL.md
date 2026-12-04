# Koble Gmail til Anbudsmonitoren

Bruk en Google-konto med Gmail aktivert. Vanlig henting fra Doffin fungerer før du kobler til Gmail. Prosjektet bruker OAuth slik at du logger inn i Googles eget nettleservindu.

1. Velg eller opprett prosjektet i [Google Cloud Console](https://console.cloud.google.com/) og aktiver [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com).
2. Åpne **Google Auth Platform**. Angi appnavn og kontaktadresse i **Branding**. For en privat Gmail-konto velger du **External** under **Audience** og legger din egen Gmail-adresse til som testbruker.
3. Under **Data Access** velger du bare `https://www.googleapis.com/auth/gmail.send`. Opprett en klient under **Clients → Create client → Desktop app**. Last ned JSON-filen til `%LOCALAPPDATA%\Doffin-monitor\gmail-client.json` på Windows. På Linux bruker du `~/.config/Doffin-monitor/gmail-client.json`. Filen hører hjemme utenfor repoet.
4. Sett `EMAIL_FROM` i den private konfigurasjonen til Gmail-adressen du vil sende fra. Sett `EMAIL_TO` til mottakeradressen. Åpne PowerShell i prosjektmappen og kjør kommandoene under. Erstatt `EIER/REPO` med det GitHub-repoet som skal sende rapporten. GitHub CLI må være innlogget med rett til å administrere repoets Actions Secrets.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe koble_gmail.py --github EIER/REPO
```

5. Velg kontoen som står i `EMAIL_FROM` i nettleseren. Kontroller at Google viser tillatelse til å **sende e-post på dine vegne**. Samtykket lagres i den private filen `gmail-token.json`. Med `--github` blir det også lagret som kryptert Actions-secret `GMAIL_OAUTH`. Kjør uten `--github` hvis du bare vil bruke lokal sending. Oppsettet sender ingen e-post.
6. Sett GitHub-hemmelighetene `EMAIL_FROM` og `EMAIL_TO`. Følg deretter [første prøvelevering](GITHUB.md#5-aktiver-levering-når-du-er-klar). For å bytte mottaker senere oppdaterer du bare `EMAIL_TO`. Avsenderens samtykke gjelder fortsatt.

**Etter første uke.** For eksterne apper i Googles publiseringsstatus **Testing** utløper fornyelsestokenet etter sju dager med denne tillatelsen. For fast drift må du vurdere **In production** i Google Auth Platform og eventuelle krav Google viser. Gi samtykke på nytt og oppdater GitHub-hemmeligheten etter overgangen. Du kan også fornye samtykket for videre testing eller trekke det tilbake under tilkoblede apper i Google-kontoen. [Google om tokenets levetid](https://developers.google.com/identity/protocols/oauth2#expiration)

Tilgangen omfatter sending. Rapportprogrammet bruker `users.messages.send`. En returnert meldings-ID bekrefter at Gmail aksepterte meldingen. Ved nettverksfeil uten bekreftelse, sjekk **Sendt** i Gmail før du prøver igjen. [Googles tillatelser](https://developers.google.com/workspace/gmail/api/auth/scopes) · [Gmails sendeendepunkt](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send)
