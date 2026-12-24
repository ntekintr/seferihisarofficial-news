import json
from pathlib import Path

import pytest

from seferihisar.domain import parse_date
from seferihisar.store import Store


@pytest.fixture
def at():
    return parse_date("2026-10-10T10:00:00+03:00")


@pytest.fixture(autouse=True)
def no_weather_source_request_from_pipeline_tests(monkeypatch):
    """The shared 10:00 clock is inside the same-day weather window (06:00-11:59).

    Pipeline tests script their own source requests; they must not reach MGM or
    consume a scripted response. Weather tests import refresh_weather directly.
    """
    monkeypatch.setattr('seferihisar.weather.refresh_weather', lambda *a, **k: None)


@pytest.fixture(autouse=True)
def dormant_generated_scene_machinery(monkeypatch):
    """Production has illustrations.GENERATED_SCENES_ENABLED = False (23 Dec 2026).

    The older cache, quota, OCR and binding tests still exercise that dormant
    code, so they opt it back in here. tests/test_generated_scenes_retired.py
    switches it off explicitly and checks the production constant itself.
    """
    monkeypatch.setattr('seferihisar.illustrations.GENERATED_SCENES_ENABLED', True)


@pytest.fixture(autouse=True)
def dormant_outage_story_machinery(monkeypatch):
    """Production has publication_policy.OUTAGE_STORIES_ENABLED = False (24 Dec 2026).

    The older power-cut, story-only and queue tests use cut notices as their
    fixtures and still exercise that dormant code, so they opt it back in here.
    tests/test_owner_rules_2026_12_24.py switches it off explicitly and checks
    the production constant itself.
    """
    monkeypatch.setattr('seferihisar.publication_policy.OUTAGE_STORIES_ENABLED', True)


@pytest.fixture
def event():
    return json.loads(Path("tests/fixtures/items.json").read_text())[0]


@pytest.fixture
def source():
    return json.loads(Path("config/sources.json").read_text())[0]


@pytest.fixture
def store(tmp_path):
    db = Store(tmp_path / "state.sqlite")
    yield db
    db.close()
