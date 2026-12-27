"""27 Dec 2026: a forecast read at 06:29, valid until 18:00, was thrown away by later timeouts."""
import json
from datetime import timedelta
from unittest.mock import Mock

import pytest
import requests

from seferihisar.domain import parse_date
from seferihisar.security import validate_public, validate_state
from seferihisar.weather import export_weather, parse_forecast, publish_weather, refresh_weather
from seferihisar.weather_data import SITE, SOURCE
from tests.test_weather_story import HTML, adapter

EIGHT = parse_date('2026-10-16T08:00:00+03:00')
EARLY = EIGHT.replace(hour=6, minute=29)


@pytest.fixture
def clock(monkeypatch):
    state = {'at': EARLY}
    monkeypatch.setattr('seferihisar.weather.now', lambda: state['at'])
    return state


def run(store, clock, at, *, html=HTML, error=None):
    clock['at'] = at
    fetcher = Mock()
    fetcher.get.return_value = (html, SOURCE)
    fetcher.get.side_effect = error
    refresh_weather(store, at, fetcher)
    return fetcher


def row(store):
    rows = store.rows('SELECT * FROM weather_stories')
    return rows[0] if rows else None


def test_the_27_december_morning_now_publishes_once(store, clock, tmp_path):
    run(store, clock, EARLY)
    first = row(store)
    for minute in (0, 15, 30, 45):
        run(store, clock, EIGHT.replace(hour=7, minute=minute), error=requests.Timeout('PRIVATE'))
    kept = row(store)
    assert kept == {**first, 'last_result': 'source_timeout'}  # Same card and successful check time.
    validate_state(store.path)
    public = tmp_path/'public'
    result = export_weather(store, public, EIGHT)
    validate_public(public)
    assert result['status'] == 'prepared' and (public/result['asset']).is_file()
    api = adapter(json.loads(kept['forecast']))
    assert publish_weather(store, EIGHT, SITE, api) == {'status': 'published'}
    assert publish_weather(store, EIGHT+timedelta(minutes=17), SITE, api) == {'status': 'already_published'}
    assert api.container.call_count == 1


@pytest.mark.parametrize('error', [requests.Timeout(), requests.ConnectionError(), requests.HTTPError(), requests.RequestException()])
def test_only_a_missing_answer_keeps_the_card(store, clock, error):
    run(store, clock, EARLY)
    run(store, clock, EIGHT, error=error)
    assert row(store)['status'] == 'prepared'


@pytest.mark.parametrize('change,code', [
    (dict(error=requests.exceptions.SSLError()), 'source_tls_failed'),
    (dict(error=ValueError('robots.txt disallows this path')), 'source_robots_denied'),
    (dict(html=HTML.replace('Seferihisar', 'Foça')), 'forecast_district_missing'),
    (dict(html=HTML.replace('16.10.2026-18:00', '17.10.2026-18:00').replace('15.10.2026-18:00', '16.10.2026-18:00')), 'forecast_invalid'),
])
def test_an_answer_that_contradicts_the_card_still_blocks_and_a_later_timeout_does_not_revive_it(store, clock, change, code):
    run(store, clock, EARLY)
    run(store, clock, EIGHT, **change)
    assert (row(store)['status'], row(store)['last_result']) == ('blocked', code)
    run(store, clock, EIGHT+timedelta(minutes=16), error=requests.Timeout())
    assert row(store)['status'] == 'blocked'


def test_night_runs_ask_until_one_answer_then_wait_for_the_morning(store, clock):
    night = EIGHT.replace(hour=0, minute=7)
    run(store, clock, night, error=requests.Timeout())
    assert row(store) is None  # A night miss is not recorded as the morning's result.
    assert run(store, clock, night.replace(hour=2)).get.call_count == 1
    assert row(store)['status'] == 'prepared'
    assert run(store, clock, night.replace(hour=3)).get.call_count == 0
    newer = HTML.replace('<td>12</td><td>20</td>', '<td>11</td><td>19</td>')
    assert run(store, clock, EIGHT.replace(hour=6, minute=7), html=newer).get.call_count == 1
    assert json.loads(row(store)['forecast'])['high'] == 19


def test_a_night_read_alone_is_enough_when_mgm_is_down_all_morning(store, clock):
    run(store, clock, EIGHT.replace(hour=0, minute=7))
    for hour in (6, 7):
        run(store, clock, EIGHT.replace(hour=hour), error=requests.Timeout())
    api = adapter(json.loads(row(store)['forecast']))
    assert publish_weather(store, EIGHT, SITE, api) == {'status': 'published'}


def test_yesterdays_card_is_never_kept_for_today(store, clock):
    run(store, clock, EARLY)
    tomorrow = EIGHT+timedelta(days=1)
    run(store, clock, tomorrow, error=requests.Timeout())
    today = store.rows('SELECT status,forecast,last_result FROM weather_stories WHERE day=?', ('2026-10-17',))
    assert today == [{'status': 'blocked', 'forecast': None, 'last_result': 'source_timeout'}]
    api = Mock()
    api.enabled.return_value = True
    assert publish_weather(store, tomorrow, SITE, api) == {'status': 'source_timeout'}
    api.container.assert_not_called()
