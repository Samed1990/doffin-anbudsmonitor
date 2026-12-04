"""Godkjenn Gmail-sending i nettleseren og lagre tilgangen privat."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import mkstemp

from google_auth_oauthlib.flow import InstalledAppFlow
from oauthlib.oauth2 import OAuth2Error
from requests import RequestException

from monitor.api import DataError
from monitor.gmail import SCOPE, TOKEN_URL, private_folder
from monitor.service import data_directory


def authorize(folder, sender):
    try:
        installed = json.loads((folder / "gmail-client.json").read_text(encoding="utf-8-sig"))["installed"]
        client = {name: installed[name] for name in ("client_id", "client_secret")}
    except (OSError, ValueError, TypeError, KeyError):
        raise DataError(f"Lagre Googles JSON-fil for en Desktop app som {folder / 'gmail-client.json'}.") from None
    config = {**client, "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": TOKEN_URL}
    flow = InstalledAppFlow.from_client_config({"installed": config}, scopes=[SCOPE], autogenerate_code_verifier=True)
    print(f"Velg {sender} i nettleseren og godkjenn sending av e-post.")
    flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=300, login_hint=sender,
                          prompt="select_account consent", authorization_prompt_message=None,
                          success_message="Du kan lukke vinduet og gå tilbake til Anbudsmonitoren.")
    token = flow.oauth2session.token
    granted = token.get("scope", [])
    scopes = granted.split() if isinstance(granted, str) else granted
    if set(scopes or []) != {SCOPE} or not token.get("refresh_token"):
        raise DataError("Google bekreftet ikke varig tilgang med bare gmail.send. Ingen tilgang ble lagret.")
    return json.dumps({**client, "refresh_token": token["refresh_token"]})


def save_token(folder, value):
    descriptor, temporary = mkstemp(dir=folder)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(value)
        os.replace(temporary, folder / "gmail-token.json")
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--github", metavar="EIER/REPO", help="Lagre også tilgangen som GitHub-secret GMAIL_OAUTH")
    args = parser.parse_args()
    data_directory()
    sender = os.getenv("EMAIL_FROM")
    if not sender:
        parser.exit(1, "Angi Gmail-avsenderen i den private EMAIL_FROM-innstillingen.\n")
    folder = private_folder()
    try:
        value = authorize(folder, sender)
        save_token(folder, value)
        if args.github:
            subprocess.run(["gh", "secret", "set", "GMAIL_OAUTH", "--repo", args.github],
                           input=value, text=True, check=True)
    except DataError as error:
        parser.exit(1, str(error) + "\n")
    except (subprocess.CalledProcessError, FileNotFoundError):
        parser.exit(1, "Kontroller lokale filer og GitHub CLI-tilgang til valgt repo.\n")
    except (OSError, OAuth2Error, RequestException, ValueError, Warning, AttributeError):
        parser.exit(1, "Gmail-oppsettet ble avbrutt. Sjekk klienttypen, samtykket og nettforbindelsen.\n")
    print("Sendetilgang lagret. Ingen melding ble sendt av oppsettet.")


if __name__ == "__main__":
    main()
