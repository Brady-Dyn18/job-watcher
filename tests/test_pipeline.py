import requests
from pathlib import Path

from job_watcher import pipeline
from job_watcher.config import SOURCES


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeSession:
    def get(self, url, **kwargs):
        if "notion" in url:
            raise requests.RequestException("simulated outage")
        return FakeResponse({"jobs": []})


def test_failed_source_does_not_stop_other_sources(tmp_path, monkeypatch):
    selected = tuple(source for source in SOURCES if source.slug in {"ramp", "notion"})
    monkeypatch.setattr(pipeline, "SOURCES", selected)
    results = pipeline.fetch_sources(tmp_path / "raw", "2026-03-01", session=FakeSession())

    assert results == [
        {"name": "Ramp", "ok": True, "count": 0, "last_successful_run": "2026-03-01"},
        {"name": "Notion", "ok": False, "count": 0, "error": "simulated outage", "last_successful_run": ""},
    ]
    assert (tmp_path / "raw" / "2026-03-01" / "ramp.json.gz").exists()
    assert not (tmp_path / "raw" / "2026-03-01" / "notion.json.gz").exists()


def test_missing_snapshot_days_finds_gaps_between_successful_runs(tmp_path):
    raw_root = tmp_path / "raw"
    for day in ("2026-03-01", "2026-03-03"):
        path = raw_root / day / "ramp.json.gz"
        path.parent.mkdir(parents=True)
        path.touch()

    assert pipeline.missing_snapshot_days(raw_root, "2026-03-04") == ["2026-03-02"]


def test_backfill_missing_days_fetches_each_gap(tmp_path, monkeypatch):
    raw_root = tmp_path / "raw"
    existing = raw_root / "2026-03-01" / "ramp.json.gz"
    existing.parent.mkdir(parents=True)
    existing.touch()
    fetched = []

    def fake_fetch(raw_path: Path, day: str, session=None):
        fetched.append(day)
        return []

    monkeypatch.setattr(pipeline, "fetch_sources", fake_fetch)

    assert pipeline.backfill_missing_days(raw_root, "2026-03-04") == ["2026-03-02", "2026-03-03"]
    assert fetched == ["2026-03-02", "2026-03-03"]
