"""Sender én MIME-melding via Gmail med en avgrenset OAuth-tillatelse."""
import base64
from email.policy import SMTP
import json
import os
from pathlib import Path

import requests

from .api import DataError

SCOPE = "https://www.googleapis.com/auth/gmail.send"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def private_folder():
    base = Path(os.environ["LOCALAPPDATA"]) if os.getenv("LOCALAPPDATA") else Path.home() / ".config"
    return base / "Doffin-monitor"


def access_token():
    try:
        raw = os.getenv("GMAIL_OAUTH") or (private_folder() / "gmail-token.json").read_text(encoding="utf-8")
        config = json.loads(raw)
        credentials = {k: config[k] for k in ("client_id", "client_secret", "refresh_token")}
        if not all(isinstance(v, str) and v for v in credentials.values()):
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError):
        raise DataError("Gmail-tilgang mangler. Kjør koble_gmail.py og oppdater GMAIL_OAUTH på GitHub.") from None
    try:
        response = requests.post(TOKEN_URL, data={**credentials, "grant_type": "refresh_token", "scope": SCOPE},
                                 timeout=30, allow_redirects=False)
        if response.status_code != 200:
            raise DataError(f"Google avviste fornyelse (HTTP {response.status_code}). Sjekk eller forny Gmail-samtykket.")
        token = response.json()
        if set(token.get("scope", SCOPE).split()) != {SCOPE}:
            raise DataError("Uventede Google-tillatelser. Koble til på nytt med bare gmail.send.")
        if not isinstance(token["access_token"], str) or not token["access_token"]:
            raise ValueError
        return token["access_token"]
    except (requests.RequestException, KeyError, AttributeError, TypeError, ValueError):
        raise DataError("Kunne ikke hente et tilgangstoken fra Google.") from None


def deliver(message):
    token = access_token()
    raw = base64.urlsafe_b64encode(message.as_bytes(policy=SMTP)).decode("ascii")
    try:
        response = requests.post(SEND_URL, headers={"Authorization": f"Bearer {token}"}, json={"raw": raw},
                                 timeout=45, allow_redirects=False)
        if response.status_code == 403:
            try:
                error = response.json().get("error", {})
                reasons = {item.get("reason") for item in error.get("errors", []) + error.get("details", [])}
            except (AttributeError, TypeError, ValueError):
                reasons = set()
            if reasons & {"SERVICE_DISABLED", "accessNotConfigured"}:
                raise DataError("Google avviste sendingen: Aktiver Gmail API i Google Cloud-prosjektet som eier OAuth-klienten.")
            if reasons & {"ACCESS_TOKEN_SCOPE_INSUFFICIENT", "insufficientPermissions"}:
                raise DataError("Google avviste sendingen: Kontroller gmail.send-samtykket og koble til på nytt.")
        if response.status_code != 200:
            raise DataError(f"Gmail bekreftet ikke sendingen (HTTP {response.status_code}).")
        if not response.json().get("id"):
            raise ValueError
    except (requests.RequestException, AttributeError, ValueError):
        raise DataError("Leveringen er ubekreftet. Sjekk Sendt i Gmail før nytt forsøk.") from None
