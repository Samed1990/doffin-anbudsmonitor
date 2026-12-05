from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest

from monitor import manual


def _slow_report(staging):
    folder = staging / "output" / staging.name.removeprefix(".hent-")
    folder.mkdir(parents=True)
    (folder / "original.xml").write_text("delvis")
    (staging / "ready").touch()
    deadline = monotonic() + 20
    while not (staging / "finish").exists():
        if monotonic() >= deadline:
            raise RuntimeError("Testen frigav ikke hentingen")
        sleep(.02)
    (folder / "rapport.json").write_text("{}")


def _wait_for_worker(work, known):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        for ready in work.glob(".hent-*/ready"):
            if ready.parent not in known:
                return ready.parent
        sleep(.02)
    pytest.fail("Henteprosessen kom ikke i gang")


def test_only_newest_report_published(tmp_path, monkeypatch):
    monkeypatch.setattr(manual, "_write_report", _slow_report)
    with ThreadPoolExecutor(max_workers=4) as pool:
        first = pool.submit(manual.fetch_latest, "min nettleser", tmp_path)
        a = _wait_for_worker(tmp_path, set())
        other = pool.submit(manual.fetch_latest, "annen nettleser", tmp_path)
        b = _wait_for_worker(tmp_path, {a})
        second = pool.submit(manual.fetch_latest, "min nettleser", tmp_path)
        c = _wait_for_worker(tmp_path, {a, b})
        third = pool.submit(manual.fetch_latest, "min nettleser", tmp_path)
        d = _wait_for_worker(tmp_path, {a, b, c})
        for replaced in (first, second):
            with pytest.raises(manual.FetchReplaced):
                replaced.result(timeout=3)
        assert not a.exists() and not c.exists()
        assert not list((tmp_path / "output").iterdir())
        for staging in (b, d):
            (staging / "finish").touch()
        folders = {third.result(timeout=5), other.result(timeout=5)}
        assert folders == set((tmp_path / "output").iterdir())
        assert all((folder / "rapport.json").is_file() for folder in folders)
        assert not list(tmp_path.glob(".hent-*"))
