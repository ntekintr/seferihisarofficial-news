"""14 Dec 2026: an uncertain weather story settles itself from GET evidence only."""
import json
from datetime import timedelta
from unittest.mock import Mock

import pytest

from seferihisar.instagram import MetaAPIError
from seferihisar.security import validate_state
from seferihisar.story_resolution import UNKNOWN, UNPUBLISHED, resolve_story
from seferihisar.weather import parse_forecast, publish_weather, refresh_weather
from seferihisar.weather_data import SITE
from tests.test_weather_story import HTML, MORNING, adapter, seed


def utc(at):
    from datetime import timezone
    return at.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+0000')


def meta_500():
    response = Mock(status_code=500)
    response.json.return_value = {'error': {'message': 'access_token=PRIVATE_PROVIDER_TEXT', 'code': 2, 'error_subcode': 99}}
    return MetaAPIError(response)


class Graph:
    """Scripted Graph answers; records every GET and every publication POST."""

    def __init__(self, api, stories=(), state=None, fail=False, paging=False):
        self.stories, self.state, self.fail, self.paging = list(stories), state, fail, paging
        self.gets, self.publishes = [], []
        api.call.side_effect = self.call

    def call(self, path, method='POST', **params):
        if method == 'GET':
            self.gets.append(path)
            if self.fail:
                raise meta_500()
            if path.endswith('/stories'):
                value = {'data': [{'id': media, 'timestamp': utc(at)} for media, at in self.stories]}
                if self.paging:
                    value['paging'] = {'next': 'https://graph.example/next'}
                return value
            return {'status_code': self.state, 'id': path}
        self.publishes.append(path)
        return {'id': '222'}


def failed_morning(store, error=None):
    """The 14 Dec sequence: a ready card, a claim, then Meta refuses the container."""
    forecast = seed(store)
    api = adapter(forecast)
    api.container.side_effect = error or meta_500()
    result = publish_weather(store, MORNING, SITE, api)
    return forecast, api, result


def row(store):
    return store.rows('SELECT status,last_result,container_id,media_id,published_at FROM weather_stories')[0]


def test_failure_names_stage_and_meta_numbers_without_provider_text(store):
    _, api, result = failed_morning(store)
    assert result == {'status': 'uncertain', 'stage': 'container', 'error': 'http_500', 'meta_code': 2, 'meta_subcode': 99}
    assert 'PRIVATE_PROVIDER_TEXT' not in json.dumps(result)
    assert row(store)['status'] == 'uncertain' and row(store)['container_id'] is None
    validate_state(store.path)
    assert b'PRIVATE_PROVIDER_TEXT' not in store.path.read_bytes()


@pytest.mark.parametrize('stage,error', [('wait', RuntimeError('Meta media processing timed out')),
                                         ('media_publish', meta_500())])
def test_later_stages_are_named_too(store, stage, error):
    forecast = seed(store)
    api = adapter(forecast)
    if stage == 'wait':
        api.wait.side_effect = error
    else:
        api.call.side_effect = error
    result = publish_weather(store, MORNING, SITE, api)
    assert (result['status'], result['stage']) == ('uncertain', stage)
    assert row(store)['container_id'] == '999'


def test_no_get_and_no_resend_while_the_claim_is_fresh(store):
    _, api, _ = failed_morning(store)
    graph = Graph(api)
    before = row(store)
    assert publish_weather(store, MORNING + timedelta(minutes=10), SITE, api) == {'status': 'awaiting_resolution'}
    assert graph.gets == [] and api.container.call_count == 1 and row(store) == before


def test_unsent_container_and_no_unrecorded_story_retries_once_and_publishes(store):
    _, api, _ = failed_morning(store)
    api.container.side_effect = None
    api.container.return_value = '999'
    # Yesterday's story and one this factory recorded do not count as the weather.
    with store.db:
        store.db.execute("INSERT INTO posts(id,item_id,revision,kind,due_at,status,payload,media_id) VALUES('a'||hex(randomblob(11)),NULL,1,'news',?,'published','{}','555')",
                         (MORNING.isoformat(),))
    graph = Graph(api, stories=[('444', MORNING - timedelta(hours=20)), ('555', MORNING + timedelta(minutes=5))])
    claims = []
    result = publish_weather(store, MORNING + timedelta(minutes=17), SITE, api, lambda: claims.append(row(store)['status']))
    assert result == {'status': 'published'}
    assert graph.gets == ['123/stories'] and graph.publishes == ['123/media_publish']
    assert api.container.call_count == 2
    assert claims == ['prepared', 'publishing', 'publishing', 'published']
    assert row(store) == {'status': 'published', 'last_result': 'published', 'container_id': '999', 'media_id': '222',
                          'published_at': (MORNING + timedelta(minutes=17)).isoformat()}
    assert publish_weather(store, MORNING + timedelta(hours=1), SITE, api) == {'status': 'already_published'}
    assert api.container.call_count == 2


def test_undeployed_card_waits_for_research_then_uses_the_single_retry(store, monkeypatch):
    _, api, _ = failed_morning(store)
    later = MORNING + timedelta(minutes=95)
    graph = Graph(api)
    api.session.head.return_value.status_code = 404
    assert publish_weather(store, later, SITE, api) == {'status': 'media_not_deployed'}
    assert row(store)['status'] == 'prepared' and row(store)['published_at'] == MORNING.isoformat()
    assert api.container.call_count == 1 and graph.publishes == []
    validate_state(store.path)
    # Research refreshes the prepared card; the retry marker survives it.
    fetcher = Mock()
    fetcher.get.return_value = (HTML, SITE)
    monkeypatch.setattr('seferihisar.weather.now', lambda: later)
    refresh_weather(store, later, fetcher)
    fetcher.get.assert_called_once()
    assert row(store)['published_at'] == MORNING.isoformat()
    fresh = parse_forecast(HTML, later)
    retry = adapter(fresh)
    retry.container.side_effect = meta_500()
    assert publish_weather(store, later + timedelta(minutes=5), SITE, retry)['status'] == 'uncertain'
    assert row(store)['last_result'] == 'retry_uncertain'
    # The second claim is also proven unsent: it is closed, never sent a third time.
    graph = Graph(retry)
    assert publish_weather(store, later + timedelta(minutes=25), SITE, retry) == {'status': 'not_published', 'resolved': 'unpublished'}
    assert row(store)['status'] == 'uncertain' and row(store)['last_result'] == 'not_published'
    assert publish_weather(store, later + timedelta(minutes=55), SITE, retry) == {'status': 'awaiting_resolution'}
    assert retry.container.call_count == 1 and graph.publishes == [] and len(graph.gets) == 1
    validate_state(store.path)


@pytest.mark.parametrize('graph_args', [
    {'stories': [('777', MORNING + timedelta(minutes=1))]},  # unrecorded story after the claim
    {'fail': True},                                         # Graph unreadable
    {'paging': True},                                       # incomplete list
])
def test_any_doubt_keeps_the_claim_and_never_resends(store, graph_args):
    _, api, _ = failed_morning(store)
    graph = Graph(api, **graph_args)
    before = row(store)
    assert publish_weather(store, MORNING + timedelta(minutes=30), SITE, api) == {'status': 'awaiting_resolution'}
    assert row(store) == before and api.container.call_count == 1 and graph.publishes == []


def test_published_container_is_recorded_with_its_single_unrecorded_story(store):
    forecast = seed(store)
    api = adapter(forecast)
    api.call.side_effect = TimeoutError_like()
    assert publish_weather(store, MORNING, SITE, api)['stage'] == 'media_publish'
    graph = Graph(api, state='PUBLISHED', stories=[('888', MORNING + timedelta(seconds=40))])
    result = publish_weather(store, MORNING + timedelta(minutes=20), SITE, api)
    assert result == {'status': 'already_published', 'resolved': 'published'}
    assert row(store)['status'] == 'published' and row(store)['media_id'] == '888'
    assert graph.gets == ['123/stories', '999'] and graph.publishes == []
    validate_state(store.path)


def test_published_container_without_a_unique_story_is_never_resent(store):
    forecast = seed(store)
    api = adapter(forecast)
    api.call.side_effect = TimeoutError_like()
    publish_weather(store, MORNING, SITE, api)
    graph = Graph(api, state='PUBLISHED', stories=[('888', MORNING), ('889', MORNING + timedelta(minutes=2))])
    assert publish_weather(store, MORNING + timedelta(minutes=20), SITE, api)['status'] == 'awaiting_resolution'
    assert row(store)['status'] == 'uncertain' and row(store)['last_result'] == 'container_published'
    publish_weather(store, MORNING + timedelta(minutes=50), SITE, api)
    assert len(graph.gets) == 2 and graph.publishes == [] and api.container.call_count == 1


@pytest.mark.parametrize('state,retried', [('ERROR', True), ('EXPIRED', True), ('FINISHED', False), ('IN_PROGRESS', False)])
def test_only_a_failed_or_expired_container_proves_no_publication(store, state, retried):
    forecast = seed(store)
    api = adapter(forecast)
    api.call.side_effect = TimeoutError_like()
    publish_weather(store, MORNING, SITE, api)
    graph = Graph(api, state=state)
    result = publish_weather(store, MORNING + timedelta(minutes=20), SITE, api)
    assert result['status'] == ('published' if retried else 'awaiting_resolution')
    assert api.container.call_count == (2 if retried else 1)


def test_no_resolution_outside_the_same_day_window(store):
    _, api, _ = failed_morning(store)
    graph = Graph(api)
    assert publish_weather(store, MORNING.replace(hour=12), SITE, api) == {'status': 'outside_window'}
    assert graph.gets == [] and row(store)['status'] == 'uncertain'


def test_resolver_rejects_malformed_story_rows():
    api = Mock(account='123')
    api.call.return_value = {'data': [{'id': '12x', 'timestamp': '2026-10-16T05:00:00+0000'}]}
    assert resolve_story(api, None, MORNING, set()) == (UNKNOWN, None)
    api.call.return_value = {'data': []}
    assert resolve_story(api, None, MORNING, set()) == (UNPUBLISHED, None)


def TimeoutError_like():
    import requests
    return requests.Timeout('access_token=PRIVATE_PROVIDER_TEXT')
