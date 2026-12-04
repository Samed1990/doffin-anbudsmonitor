"""Lokal, manuell reserve for ingeniøren. Start med python app.py."""
import os
import re
import secrets
from datetime import datetime

from flask import Flask, Response, abort, redirect, render_template, request, send_from_directory, session, url_for

from monitor.api import DataError
from monitor.core import OSLO, ROOT, UNKNOWN, read_json
from monitor.reports import norwegian_date
from monitor.service import data_directory, run

app = Flask(__name__)
# På Render settes hostnavn, passord og SECRET_KEY via miljøvariabler. Lokalt gjelder localhost uten passord.
HOSTS = [host for host in (os.getenv("RENDER_EXTERNAL_HOSTNAME"), "127.0.0.1", "localhost") if host]
DEPLOYED = bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32), TRUSTED_HOSTS=HOSTS,
                  SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_SECURE=DEPLOYED, MAX_CONTENT_LENGTH=4096)
app.jinja_env.filters["dato"] = norwegian_date
RUN = re.compile(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}")


@app.before_request
def require_password():
    if request.path == "/healthz":
        return None
    password = os.getenv("APP_PASSWORD")
    if DEPLOYED and not password:
        abort(503, "APP_PASSWORD mangler. Appen er låst til passord er satt.")
    if not password:
        return None
    auth = request.authorization
    if auth and secrets.compare_digest(auth.password.encode(), password.encode()):
        return None
    return Response("Innlogging kreves.", 401, {"WWW-Authenticate": 'Basic realm="Doffin-monitor"'})


def directory(key):
    if key == "eksempel":
        return ROOT / key
    if not RUN.fullmatch(key):
        abort(404)
    return data_directory() / "output" / key


def dashboard(key=None, error=None):
    report = None
    if key:
        path = directory(key) / "rapport.json"
        if not path.is_file():
            abort(404)
        report = read_json(path)
    session.setdefault("token", secrets.token_urlsafe(24))
    return render_template("dashboard.html", r=report, key=key, error=error, unknown=UNKNOWN,
                           today=datetime.now(OSLO).date().isoformat())


@app.get("/healthz")
def healthz():
    return "ok"


@app.get("/")
def index():
    folder = data_directory() / "output"
    last = max((p.parent.name for p in folder.glob("*/rapport.json") if RUN.fullmatch(p.parent.name)), default=None)
    return dashboard(last)


@app.get("/rapport/<key>")
def show(key):
    return dashboard(key)


@app.post("/hent")
def fetch():
    submitted = request.form.get("token", "").encode()
    if not session.get("token") or not secrets.compare_digest(submitted, session["token"].encode()):
        abort(403)
    try:
        _, folder = run(catch_up=False)
    except (DataError, OSError, ValueError) as exc:
        message = str(exc) if isinstance(exc, DataError) else "Kunne ikke lese innstillinger eller lagre rapporten."
        return dashboard(error=message), 503
    return redirect(url_for("show", key=folder.name), code=303)


@app.get("/last-ned/<key>/<ext>")
def download(key, ext):
    if ext not in {"xlsx", "csv", "json", "html"}:
        abort(404)
    return send_from_directory(directory(key), f"rapport.{ext}", as_attachment=True)


@app.after_request
def secure(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
