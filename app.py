"""Lokal, manuell reserve for ingeniøren. Start med python app.py."""
import os
import re
import secrets
from datetime import date, datetime

from flask import Flask, Response, abort, redirect, render_template, request, send_from_directory, session, url_for

from monitor.api import DataError, Doffin
from monitor.core import OSLO, ROOT, UNKNOWN, read_json
from monitor.manual import FetchReplaced, fetch_latest, status as fetch_progress
from monitor.reports import norwegian_date
from monitor.service import data_directory
from monitor.wordlist import CORRECTIONS

app = Flask(__name__)
# På Render settes hostnavn, passord og SECRET_KEY via miljøvariabler. Lokalt gjelder localhost uten passord.
HOSTS = [host for host in (os.getenv("RENDER_EXTERNAL_HOSTNAME"), "127.0.0.1", "localhost") if host]
DEPLOYED = bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32), TRUSTED_HOSTS=HOSTS,
                  SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_SECURE=DEPLOYED, MAX_CONTENT_LENGTH=4096)
app.jinja_env.filters["dato"] = norwegian_date
RUN = re.compile(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}")
SEARCH_TERMS = {
    group: list(dict.fromkeys(CORRECTIONS.get(word, word) for word in words))
    for group, words in read_json(ROOT / "config/search_terms.json").items()
}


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


def dashboard(key=None, error=None, **search_context):
    report = None
    if key:
        path = directory(key) / "rapport.json"
        if not path.is_file():
            abort(404)
        report = read_json(path)
        # Eldre rapporter var gruppert etter treffgrunnlag. Behold rekkefølgen innen hver dato.
        report["records"].sort(key=lambda row: row["published"], reverse=True)
    session.setdefault("token", secrets.token_urlsafe(24))
    return render_template("dashboard.html", r=report, key=key, error=error, unknown=UNKNOWN,
                           today=datetime.now(OSLO).date().isoformat(), suggestions=SEARCH_TERMS, **search_context)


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


@app.get("/sok")
def search():
    query = request.args.get("q", "").strip()
    if not query:
        return redirect(url_for("index"))
    context = dict(query=query, searching=True)
    try:
        page = int(request.args.get("page", "1"))
        start = date.fromisoformat(request.args["fra"]) if request.args.get("fra") else None
        end = date.fromisoformat(request.args["til"]) if request.args.get("til") else None
        if len(query) > 250 or not 1 <= page <= 10 or (start and end and start > end):
            raise ValueError
    except ValueError:
        return dashboard(**context, search_error="Kontroller søketeksten, sidenummeret og datoene."), 400
    context.update(page=page, start=start, end=end)
    try:
        data_directory()  # Laster lokal API-konfigurasjon ved behov.
        client = Doffin(os.getenv("DOFFIN_API_KEY"))
        try:
            results = client.search_text(query, page, start, end)
        finally:
            client.session.close()
    except (DataError, OSError) as exc:
        message = str(exc) if isinstance(exc, DataError) else "Kunne ikke lese API-konfigurasjonen."
        return dashboard(**context, search_error=message), 503
    if page > max(1, results["pages"]):
        return dashboard(**context, search_error="Denne resultatsiden finnes ikke lenger. Kjør søket på nytt."), 404
    return dashboard(**context, results=results)


@app.post("/hent")
def fetch():
    submitted = request.form.get("token", "").encode()
    json_response = request.accept_mimetypes.best == "application/json"
    if not session.get("token") or not secrets.compare_digest(submitted, session["token"].encode()):
        abort(403)
    try:
        folder = fetch_latest(session["token"], data_directory())
    except FetchReplaced:
        message = "En nyere henting i denne nettleseren har overtatt."
        return ({"error": message} if json_response else dashboard(error=message)), 409
    except (DataError, OSError, ValueError) as exc:
        message = str(exc) if isinstance(exc, DataError) else "Kunne ikke lese innstillinger eller lagre rapporten."
        return ({"error": message} if json_response else dashboard(error=message)), 503
    report_url = url_for("show", key=folder.name)
    return {"url": report_url} if json_response else redirect(report_url, code=303)


@app.get("/hent/status")
def fetch_status():
    token = session.get("token")
    return (fetch_progress(token) if token else None) or {"text": None}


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
