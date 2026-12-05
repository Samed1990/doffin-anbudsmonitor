"""Manuell henting i en avbrytbar prosess per nettleserøkt."""
import json
import os
from multiprocessing import get_context
from multiprocessing.connection import wait
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from .api import DataError
from .service import run


class FetchReplaced(Exception):
    pass


# Flask lokalt og Render bruker én serverprosess med flere forespørselstråder.
_lock = Lock()
_active = {}
_staging = {}


def _progress_writer(staging):
    path = staging / "progress.json"

    def write(text, done=None, total=None, waiting=None):
        try:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(dict(text=text, done=done, total=total, waiting=waiting)), encoding="utf-8")
            os.replace(temporary, path)
        except OSError:
            pass  # Statusen er bare informasjon. Den skal aldri stoppe hentingen.
    return write


def _write_report(staging):
    try:
        # Staging ligger i datamappen. XML-filene gjenbrukes mellom forsøk, også avbrutte.
        run(work=staging, progress=_progress_writer(staging), cache=staging.parent / "cache")
    except DataError as exc:
        (staging / "error.txt").write_text(str(exc), encoding="utf-8")


def status(owner):
    """Siste kjente status for nettleserøktens aktive henting, eller None."""
    with _lock:
        staging = _staging.get(owner)
    if staging is None:
        return None
    try:
        data = json.loads((staging / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return dict(text=data.get("text") or "Starter henting …", done=data.get("done"),
                total=data.get("total"), waiting=data.get("waiting"))


def fetch_latest(owner, work):
    output = work / "output"
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".hent-", dir=work) as temporary:
        staging = Path(temporary)
        process = get_context("spawn").Process(target=_write_report, args=(staging,), daemon=True)
        with _lock:
            process.start()
            previous = _active.get(owner)
            _active[owner] = process
            _staging[owner] = staging
            if previous is not None and previous.is_alive():
                previous.kill()
        try:
            # En erstatning vekker denne tråden selv under HTTP-venting og nye forsøk.
            wait([process.sentinel])
            with _lock:
                if _active.get(owner) is not process:
                    raise FetchReplaced
                error = staging / "error.txt"
                if error.exists():
                    raise DataError(error.read_text(encoding="utf-8"))
                report = next((staging / "output").glob("*/rapport.json"), None)
                if process.exitcode != 0 or report is None:
                    raise DataError("Hentingen ble avbrutt før rapporten var ferdig. Prøv igjen.")
                destination = output / report.parent.name
                report.parent.rename(destination)
                return destination
        finally:
            with _lock:
                if _active.get(owner) is process:
                    del _active[owner]
                    del _staging[owner]
                if process.is_alive():
                    process.kill()
                process.join()
                process.close()
