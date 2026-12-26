"""13 Dec 2026: readers that keep timing out wait longer between attempts, never
slow the healthy readers, and show on the panel after two unreadable days."""
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

from seferihisar import source_backoff
from seferihisar.pipeline import run
from seferihisar.security import validate_state
from seferihisar.source_backoff import Backoff, DEFERRED, state, unreadable
from seferihisar.store import Store


def runs(*codes):
    return [{'slow': code} if code else {} for code in codes]


@pytest.mark.parametrize('history,failures,waited,defer', [
    (runs(), 0, 0, False),
    (runs('source_timeout'), 1, 0, False),
    (runs('source_timeout', 'source_timeout'), 2, 0, False),
    (runs('source_timeout', 'source_timeout', 'source_timeout'), 3, 0, True),
    (runs(DEFERRED, 'source_timeout', 'source_timeout', 'source_timeout'), 3, 1, True),
    (runs(DEFERRED, DEFERRED, 'source_timeout', 'source_timeout', 'source_timeout'), 3, 2, False),
    (runs('source_connection_failed', DEFERRED, DEFERRED, 'source_timeout', 'source_timeout', 'source_timeout'), 4, 0, True),
    # A success or a different answer (403, parse) ends the streak.
    (runs('source_timeout', None, 'source_timeout', 'source_timeout'), 1, 0, False),
    (runs('source_timeout', 'source_http_403', 'source_timeout', 'source_timeout'), 1, 0, False),
    (runs('source_parse_failed', 'source_parse_failed', 'source_parse_failed'), 0, 0, False),
])
def test_only_a_network_failure_streak_backs_off(history, failures, waited, defer):
    value = state(history, 'slow')
    assert (value.failures, value.waited, value.defer) == (failures, waited, defer)


def test_the_wait_grows_and_is_capped():
    assert [Backoff(n).wait_runs for n in range(1, 9)] == [0, 0, 2, 4, 8, 8, 8, 8]


def sources_file(tmp_path, *ids):
    base = json.loads(Path('config/sources.json').read_text(encoding='utf-8'))[0]
    sources = [{**base, 'id': sid, 'name': sid, 'url': f'https://{sid}.example.org/feed/', 'kind': 'rss',
                'enabled': True, 'access': 'robots', 'trusted': True} for sid in ids]
    path = tmp_path / 'sources.json'
    path.write_text(json.dumps(sources))
    return path


def test_a_timing_out_reader_waits_and_the_healthy_one_is_read_every_run(tmp_path, at):
    config = sources_file(tmp_path, 'slow', 'healthy')
    calls = []

    def collect(source, fetcher, tracked):
        calls.append(source['id'])
        if source['id'] == 'slow':
            raise requests.Timeout('PRIVATE_DETAIL')
        return [], [], []

    observed = []
    with patch('seferihisar.pipeline.collect_source', side_effect=collect):
        for index in range(7):
            calls.clear()
            run(tmp_path / 'state.sqlite', tmp_path / f'public-{index}', config, at + timedelta(minutes=30 * index))
            observed.append(('slow' in calls, 'healthy' in calls))
    # Three failures, two skipped runs, one more attempt, then a longer wait.
    assert observed == [(True, True), (True, True), (True, True), (False, True), (False, True),
                        (True, True), (False, True)]
    store = Store(tmp_path / 'state.sqlite')
    try:
        latest = json.loads(store.rows('SELECT errors FROM runs ORDER BY id DESC LIMIT 1')[0]['errors'])
        assert latest == [{'source_id': 'slow', 'code': DEFERRED}]
        health = {r['source_id']: r for r in store.rows('SELECT * FROM source_health')}
        # The last real observation is kept; a skipped run is not a new check.
        assert health['slow']['status'] == 'failed'
        assert health['slow']['checked_at'] < health['healthy']['checked_at']
        validate_state(store.path)
    finally:
        store.close()
    public = (tmp_path / 'public-6' / 'data.json').read_text(encoding='utf-8')
    assert 'PRIVATE_DETAIL' not in public


def test_a_slow_run_leaves_failing_readers_for_the_next_run(tmp_path, at, monkeypatch):
    config = sources_file(tmp_path, 'slow', 'healthy', 'later')
    monkeypatch.setattr(source_backoff, 'COLLECT_BUDGET_SECONDS', 0)
    calls = []

    def collect(source, fetcher, tracked):
        calls.append(source['id'])
        if source['id'] == 'slow':
            raise requests.Timeout()
        return [], [], []

    with patch('seferihisar.pipeline.collect_source', side_effect=collect):
        run(tmp_path / 'state.sqlite', tmp_path / 'public-1', config, at)
        calls.clear()
        run(tmp_path / 'state.sqlite', tmp_path / 'public-2', config, at + timedelta(minutes=30))
    # Past the budget only the reader that failed last time waits.
    assert calls == ['healthy', 'later']


def seed_runs(store, at, hours, failing):
    with store.db:
        for hour in range(hours, -1, -1):
            stamp = (at - timedelta(hours=hour)).isoformat()
            errors = [{'source_id': sid, 'code': code(hour)} for sid, code in failing.items() if code(hour)]
            store.db.execute('INSERT INTO runs(started_at,finished_at,collected,errors) VALUES (?,?,?,?)',
                             (stamp, stamp, 0, json.dumps(errors)))


def test_two_days_without_a_single_read_is_shown_with_its_known_cause(store, at):
    sources = [{'id': 'blocked', 'enabled': True, 'cloud_blocked': 'Bulut zaman aşımı'},
               {'id': 'insta', 'enabled': True, 'quiet_acknowledged': 'API okuyamıyor',
                'alternative_sources': ['seferihisar-belediye']},
               {'id': 'flaky', 'enabled': True}, {'id': 'off', 'enabled': False}]
    seed_runs(store, at, 50, {'blocked': lambda h: DEFERRED if h % 3 else 'source_timeout',
                              'insta': lambda h: 'instagram_source_unavailable',
                              'flaky': lambda h: None if h == 7 else 'source_timeout',
                              'off': lambda h: 'source_timeout'})
    assert unreadable(store, sources, at) == [
        {'source_id': 'blocked', 'days': 2, 'code': 'source_timeout', 'cloud_blocked': True,
         'acknowledged': True, 'alternatives': []},
        {'source_id': 'insta', 'days': 2, 'code': 'instagram_source_unavailable', 'cloud_blocked': False,
         'acknowledged': True, 'alternatives': ['seferihisar-belediye']}]


def test_a_short_history_is_not_called_two_days(store, at):
    seed_runs(store, at, 20, {'down': lambda h: 'source_timeout'})
    assert unreadable(store, [{'id': 'down', 'enabled': True}], at) == []


def test_reviewed_source_decisions():
    sources = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
    # The festival domain now only serves a parking page: no feed to read.
    assert sources['teosfest']['enabled'] is False and '/lander' in sources['teosfest']['disabled_reason']
    for sid in ('seferihisar-life', 'teos-kultur-sanat', 'sehayder'):
        assert sources[sid]['enabled'] and 'engel aşılmaz' in sources[sid]['cloud_blocked']
    belediye = sources['instagram-seferihisar-belediye']
    assert not belediye['enabled']  # 26 Dec 2026: its website readers carry the news.
    assert belediye['alternative_sources'] == ['seferihisar-belediye', 'seferihisar-duyurular', 'seferihisar-calendar']
    assert all(sources[a]['enabled'] for a in belediye['alternative_sources'])
    catalog = {e['id']: e for e in json.loads(Path('config/source_catalog.json').read_text(encoding='utf-8'))}
    assert catalog['teosfest']['status'] == 'retired'
