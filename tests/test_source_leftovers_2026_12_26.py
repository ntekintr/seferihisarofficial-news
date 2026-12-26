"""26 Dec 2026, second pass: readers that cannot work are off with a working
replacement, and a reader that only sometimes fails no longer waits for hours."""
import json
from pathlib import Path

import pytest

from seferihisar.collect import Fetcher
from seferihisar.instagram_sources import instagram_sources, username
from seferihisar.source_backoff import DEFERRED, MAX_WAIT_RUNS, plan, state, wait_limit
from seferihisar.source_photos import photo_credits

SOURCES = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
CATALOG = {e.get('reader_id', e['id']): e for e in json.loads(Path('config/source_catalog.json').read_text(encoding='utf-8'))}
OFF = ('eshot', 'izmir-tarim', 'bubilet', 'bubilet-bademler', 'instagram-seferihisar-belediye')
TIMEOUT = {'x': 'source_timeout'}


@pytest.mark.parametrize('sid', OFF)
def test_a_reader_that_never_works_is_off_with_its_reason_and_live_replacements(sid):
    source = SOURCES[sid]
    assert source['enabled'] is False and '26 Aralık 2026' in source['disabled_reason']
    assert all(SOURCES[other]['enabled'] for other in source.get('alternative_sources', []))
    assert CATALOG[sid]['status'] == 'retired' and CATALOG[sid]['note'] == source['disabled_reason']


def test_refusing_hosts_are_no_longer_asked():
    assert not Fetcher(list(SOURCES.values())).hosts & {'www.eshot.gov.tr', 'izmir.tarimorman.gov.tr', 'www.bubilet.com.tr'}


@pytest.mark.parametrize('sid,name,site', [
    ('instagram-eshot', 'eshotgm', 'https://www.eshot.gov.tr/'),
    ('instagram-gazete-yenigun', 'gazeteyenigun.com.tr', 'https://www.gazeteyenigun.com.tr/')])
def test_a_blocked_site_is_followed_on_its_own_verified_profile(sid, name, site):
    source = SOURCES[sid]
    assert username(source) == name and source['verified_profile_link'] == site
    assert source in instagram_sources(SOURCES.values()) and CATALOG[sid]['status'] == 'connected'
    assert len(instagram_sources(SOURCES.values())) <= 20
    # The owner permitted its photographs on 26 Dec 2026, always with a credit.
    assert photo_credits()[sid] == source['photo_permission']['credit']


def test_a_sometimes_failing_paper_waits_one_run_at_most():
    for sid in ('seferihisar-life', 'sehayder', 'teos-kultur-sanat'):
        assert SOURCES[sid]['enabled'] and wait_limit(SOURCES[sid]) == 1
    failures = [TIMEOUT] * 6
    assert state(failures, 'x', 1).defer
    assert not state([{'x': DEFERRED}] + failures, 'x', 1).defer
    # Every other reader keeps the long wait.
    assert state([{'x': DEFERRED}] * 7 + failures, 'x').defer
    assert not state([{'x': DEFERRED}] * 8 + failures, 'x').defer


@pytest.mark.parametrize('value', [None, -1, MAX_WAIT_RUNS + 1, '1', True, 1.0])
def test_an_unreviewed_limit_falls_back_to_the_normal_wait(value):
    assert wait_limit({'max_wait_runs': value}) == MAX_WAIT_RUNS


def test_the_plan_uses_each_sources_own_limit(store, at):
    with store.db:
        for _ in range(6):
            store.db.execute('INSERT INTO runs(started_at,finished_at,collected,errors) VALUES (?,?,0,?)',
                             (at.isoformat(), at.isoformat(), json.dumps(
                                 [{'source_id': s, 'code': 'source_timeout'} for s in ('a', 'b')])))
    result = plan(store, [{'id': 'a', 'max_wait_runs': 1}, {'id': 'b'}])
    assert (result['a'].wait_runs, result['b'].wait_runs) == (1, 8)
