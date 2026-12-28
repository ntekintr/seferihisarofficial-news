"""28 Dec 2026: MGM was silent for a second morning; a second open source now supplies the card."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import requests

from seferihisar import weather as w
from seferihisar import weather_backup as wb
from seferihisar.domain import TZ
from seferihisar.security import validate_state
from seferihisar.store import Store
from seferihisar.weather import refresh_weather  # Direct import: conftest silences the module's own name.
from seferihisar.weather_data import BACKUP_CREDIT, BACKUP_SOURCE, SOURCE, credit, validate_forecast

MORNING = datetime(2026, 12, 29, 6, 20, tzinfo=TZ)
TEXT = (Path(__file__).parent/'fixtures/metno-seferihisar-20261228.json').read_text(encoding='utf-8')
MGM = dict(date='2026-12-29', place='Seferihisar', condition='Parçalı bulutlu', low=None, high=9,
           period_start='2026-12-29T06:00:00+03:00', period_end='2026-12-29T18:00:00+03:00',
           fetched_at=MORNING.isoformat(), source_url=SOURCE, display_version=w.DISPLAY_VERSION, brand_version=w.BRAND_VERSION)


class Reader:
    def __init__(self, text=TEXT, error=None):
        self.text, self.error, self.urls = text, error, []

    def get(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.text, url


def changed(edit):
    data = json.loads(TEXT)
    edit(data)
    return json.dumps(data)


def hourly(data):
    return [e['data'] for e in data['properties']['timeseries']
            if '2026-12-29T03' <= e['time'] < '2026-12-29T15' and 'next_1_hours' in e['data']]


def with_symbols(symbol, amount, *, first=99):
    def edit(data):
        for number, entry in enumerate(hourly(data)):
            entry['next_1_hours']['summary']['symbol_code'] = symbol if number < first else 'cloudy'
            entry['next_1_hours']['details']['precipitation_amount'] = amount if number < first else 0
            entry['instant']['details']['cloud_area_fraction'] = 90
    return changed(edit)


@pytest.fixture
def state(tmp_path, monkeypatch):
    clock = {'at': MORNING}
    monkeypatch.setattr(w, 'now', lambda: clock['at'])
    store = Store(tmp_path/'state.sqlite')

    def run(at=MORNING, *, mgm=requests.Timeout(), backup=None):
        clock['at'] = at
        monkeypatch.setattr(w, 'parse_forecast', lambda html, at: dict(MGM, fetched_at=at.isoformat()) if at else None)
        refresh_weather(store, at, Reader('', mgm if isinstance(mgm, Exception) else None), backup)
        rows = store.rows('SELECT * FROM weather_stories')
        validate_state(store.path)
        return rows[-1] if rows else None
    yield store, run
    store.close()


def test_the_silent_mornings_of_27_and_28_december_now_have_a_card(state, tmp_path):
    store, run = state
    row = run(backup=Reader())
    value = json.loads(row['forecast'])
    assert (row['status'], row['last_result']) == ('prepared', 'source_timeout')  # MGM's own reason stays visible.
    assert value['source_url'] == BACKUP_SOURCE and value['high'] == 13 and value['low'] is None
    from PIL import Image
    result = w.export_weather(store, tmp_path/'public', MORNING)
    with Image.open(tmp_path/'public'/result['asset']) as card:
        assert card.size == (1080, 1920)


def test_without_the_second_source_the_morning_was_lost(state):
    _, run = state
    row = run()
    assert (row['status'], row['forecast'], row['last_result']) == ('blocked', None, 'source_timeout')


@pytest.mark.parametrize('error', [requests.Timeout(), requests.exceptions.SSLError(), ValueError('robots.txt disallows this path'),
                                   w.ForecastError('forecast_district_missing')])
def test_any_failed_mgm_read_is_replaced(state, error):
    _, run = state
    assert run(mgm=error, backup=Reader())['status'] == 'prepared'


def test_mgm_stays_first_and_the_backup_is_not_even_asked(state):
    _, run = state
    backup = Reader()
    row = run(mgm=None, backup=backup)
    assert json.loads(row['forecast'])['source_url'] == SOURCE and backup.urls == []


def test_a_later_mgm_answer_replaces_the_backup_card(state):
    _, run = state
    run(backup=Reader())
    row = run(MORNING+timedelta(minutes=30), mgm=None, backup=Reader())
    assert json.loads(row['forecast'])['source_url'] == SOURCE


def test_a_ready_backup_card_is_kept_so_its_deployed_picture_stays_valid(state):
    _, run = state
    first = run(backup=Reader())
    again = Reader()
    for minutes, error in ((30, requests.Timeout()), (60, requests.exceptions.SSLError())):
        assert run(MORNING+timedelta(minutes=minutes), mgm=error, backup=again)['forecast'] == first['forecast']
    assert again.urls == []


def test_the_night_waits_for_mgm(state):
    _, run = state
    backup = Reader()
    assert run(MORNING.replace(hour=2), backup=backup) is None and backup.urls == []


@pytest.mark.parametrize('status', ['publishing', 'published', 'uncertain'])
def test_a_started_story_is_never_touched(state, status):
    store, run = state
    run(backup=Reader())
    with store.db:
        store.db.execute("UPDATE weather_stories SET status=?,published_at=?,container_id='1',media_id='2'",
                         (status, MORNING.replace(hour=8).isoformat()))
    before = store.rows('SELECT * FROM weather_stories')
    backup = Reader()
    run(MORNING.replace(hour=8, minute=20), backup=backup)
    assert store.rows('SELECT * FROM weather_stories') == before and backup.urls == []


@pytest.mark.parametrize('text', [
    '', '<html>', '{}', '[]',
    changed(lambda d: d['geometry'].update(coordinates=[29.0, 41.0, 5])),
    changed(lambda d: d['properties']['meta'].update(updated_at='2026-12-27T01:00:00Z')),
    changed(lambda d: d['properties']['meta']['units'].update(air_temperature='fahrenheit')),
    changed(lambda d: d['properties'].update(timeseries=[e for e in d['properties']['timeseries'] if 'T10' not in e['time']])),
    changed(lambda d: [e['instant']['details'].update(air_temperature=99) for e in hourly(d)]),
    changed(lambda d: [e['instant']['details'].update(air_temperature=None) for e in hourly(d)]),
    with_symbols('frogs', 1)])
def test_a_doubtful_answer_makes_no_card(state, text):
    _, run = state
    row = run(backup=Reader(text))
    assert (row['status'], row['forecast'], row['last_result']) == ('blocked', None, 'source_timeout')


def test_both_sources_silent_stays_blocked(state):
    _, run = state
    assert run(backup=Reader(error=requests.ConnectionError()))['status'] == 'blocked'


@pytest.mark.parametrize('symbol,amount,first,expected', [
    ('rain', 1.0, 99, 'Çok bulutlu, yağmurlu'),
    ('lightrain', 0.05, 99, 'Çok bulutlu, hafif yağmurlu'),
    ('rainshowers_day', 2.0, 3, 'Çok bulutlu, yer yer sağanak yağışlı'),
    ('heavyrainshowersandthunder_day', 4.0, 3, 'Çok bulutlu, yer yer gök gürültülü sağanak yağışlı'),
    ('lightsnow', 0.5, 99, 'Çok bulutlu, kar yağışlı'),
    ('lightssnowshowersandthunder_day', 1.0, 99, 'Çok bulutlu, gök gürültülü kar yağışlı'),
    ('sleet', 1.0, 99, 'Çok bulutlu, karla karışık yağmurlu'),
    ('fog', 0, 99, 'Çok bulutlu, sisli'),
    ('fog', 0, 2, 'Çok bulutlu, yer yer sisli'),
    ('cloudy', 0, 99, 'Çok bulutlu')])
def test_turkish_wording_of_every_family(symbol, amount, first, expected):
    condition, _ = wb.day_forecast(with_symbols(symbol, amount, first=first), MORNING.date(), MORNING)
    assert condition == expected


def test_only_the_second_source_is_named_on_its_card():
    value = wb.parse_backup(TEXT, MORNING)
    assert credit(value) == BACKUP_CREDIT and credit(MGM) is None
    with pytest.raises(ValueError):
        validate_forecast(dict(value, source_url=BACKUP_SOURCE.replace('lat=', 'lat=1')))


def test_the_production_run_passes_the_second_source():
    source = (Path(w.__file__).parents[1]/'seferihisar/pipeline.py').read_text(encoding='utf-8')
    assert 'backup=backup_reader())' in source
    assert wb.backup_reader().hosts == {'api.met.no'}
