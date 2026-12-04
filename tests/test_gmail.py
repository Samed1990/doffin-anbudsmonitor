import base64
import json
from email.message import EmailMessage
from unittest.mock import MagicMock, patch

import pytest
import requests

from koble_gmail import authorize, save_token
from monitor.api import DataError
from monitor.gmail import SEND_URL, SCOPE, TOKEN_URL, deliver


@pytest.fixture
def credentials(monkeypatch):
    data = {"client_id": "test-id", "client_secret": "test-secret", "refresh_token": "test-refresh"}
    monkeypatch.setenv("GMAIL_OAUTH", json.dumps(data))


def test_send_only_transport(credentials):
    message = EmailMessage()
    message["To"] = "test@example.invalid"
    message.set_content("Eksempel")
    token = MagicMock(status_code=200)
    token.json.return_value = {"access_token": "test-access", "scope": SCOPE}
    accepted = MagicMock(status_code=200)
    accepted.json.return_value = {"id": "test-message-id"}
    with patch("monitor.gmail.requests.post", side_effect=[token, accepted]) as post:
        deliver(message)
    refresh, send = post.call_args_list
    assert refresh.args == (TOKEN_URL,) and refresh.kwargs["data"]["scope"] == SCOPE
    assert send.args == (SEND_URL,) and send.kwargs["headers"]["Authorization"] == "Bearer test-access"
    assert b"To: test@example.invalid" in base64.urlsafe_b64decode(send.kwargs["json"]["raw"])
    assert not refresh.kwargs["allow_redirects"] and not send.kwargs["allow_redirects"]


@pytest.mark.parametrize("status,scope", [(400, SCOPE), (200, SCOPE + " broader-permission")])
def test_refuse_invalid_credentials_before_sending(credentials, status, scope):
    response = MagicMock(status_code=status)
    response.json.return_value = {"scope": scope, "access_token": "test"}
    with patch("monitor.gmail.requests.post", return_value=response) as post, pytest.raises(DataError):
        deliver(EmailMessage())
    assert post.call_count == 1


def test_uncertain_delivery_is_not_retried(credentials):
    with patch("monitor.gmail.access_token", return_value="test"), patch(
        "monitor.gmail.requests.post", side_effect=requests.Timeout
    ) as post, pytest.raises(DataError, match="ubekreftet"):
        deliver(EmailMessage())
    assert post.call_count == 1


def test_local_consent_and_private_storage(tmp_path):
    (tmp_path / "gmail-client.json").write_text(json.dumps({"installed": {"client_id": "id", "client_secret": "secret"}}))
    with patch("koble_gmail.InstalledAppFlow.from_client_config") as factory:
        flow = factory.return_value
        flow.oauth2session.token = {"scope": [SCOPE], "refresh_token": "test-refresh", "access_token": "short-lived"}
        value = authorize(tmp_path, "test@example.invalid")
        assert factory.call_args.kwargs == {"scopes": [SCOPE], "autogenerate_code_verifier": True}
        assert flow.run_local_server.call_args.kwargs["host"] == "127.0.0.1"
        assert flow.run_local_server.call_args.kwargs["login_hint"] == "test@example.invalid"
        save_token(tmp_path, value)
        stored = json.loads((tmp_path / "gmail-token.json").read_text())
        assert set(stored) == {"client_id", "client_secret", "refresh_token"}
        flow.oauth2session.token["scope"].append("another-scope")
        with pytest.raises(DataError):
            authorize(tmp_path, "test@example.invalid")
