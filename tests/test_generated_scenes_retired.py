"""Owner, 23 Dec 2026: "fotoğrafsız paylaşım olmasın alakasız ai görseli de
olmasın istiyorum". No news or event card gets a generated picture; a card
without its own source photo waits, and nothing already bound to a scene goes out."""
import ast
import json
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

from seferihisar import illustrations
from seferihisar.domain import digest
from seferihisar.illustrations import Illustrator, image_key
from seferihisar.instagram import prepare_story_jobs, publish_one
from seferihisar.operations import FAILURES, STATUSES
from seferihisar.schedule import queue_item
from seferihisar.store import Store
from seferihisar.visual_policy import generated_scene, image_reason

from test_irrelevant_visual_gates import AT, PARKING, adapter, assets_for, bind_scene


@pytest.fixture(autouse=True)
def production_policy(monkeypatch):
    monkeypatch.setattr('seferihisar.illustrations.GENERATED_SCENES_ENABLED', False)


def test_the_production_constant_is_off():
    tree = ast.parse(Path(illustrations.__file__).read_text(encoding='utf-8'))
    values = [node.value.value for node in tree.body if isinstance(node, ast.Assign)
              and any(getattr(t, 'id', None) == 'GENERATED_SCENES_ENABLED' for t in node.targets)]
    assert values == [False]


def research_illustrator(store, tmp_path, monkeypatch):
    monkeypatch.setenv('ILLUSTRATIONS_ENABLED', 'true')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'test-token')
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'a' * 32)
    monkeypatch.setattr('seferihisar.illustrations.ocr_available', lambda: True)
    return Illustrator(store, AT, tmp_path / 'images', session=Mock())


def test_a_reviewed_topic_gets_no_new_cached_or_stock_scene(tmp_path, monkeypatch):
    render, reuse = Mock(), Mock()
    monkeypatch.setattr(Illustrator, 'render', lambda self, prompt: render(prompt))
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        key, _ = store.upsert(PARKING, AT.isoformat())
        item = store.items()[0]
        store.db.execute('INSERT INTO illustrations VALUES (?,?,?,?,?,?,?)',
                         (image_key(item), key, 'ready', b'\xff\xd8cached', 1, AT.isoformat(), AT.isoformat()))
        store.db.commit()
        generator = research_illustrator(store, tmp_path, monkeypatch)
        monkeypatch.setattr(generator, '_reuse_scene', lambda *args: reuse())
        assert generator.image(item, True) is None and generator.image(item, False) is None
        assert render.call_count == reuse.call_count == 0
        assert generator.stats['generated_scene_disabled'] == 2
        assert generator.stats['generated_scenes_enabled'] is False and generator.stats['attempted'] == 0


def test_research_drops_a_prepared_scene_binding(store, tmp_path, monkeypatch):
    key, _ = store.upsert(PARKING, AT.isoformat())
    queue_item(store, {**PARKING, 'id': key, 'revision': 1}, 'news', AT, AT)
    card = bind_scene(store, key)
    generator = research_illustrator(store, tmp_path, monkeypatch)
    assert generator.for_post(card, {i['id']: i for i in store.items()}) == {}
    assert card['illustration_keys'] == {}
    stored = next(p for p in store.posts() if p['item_id'] == key)
    assert stored['illustration_keys'] == {}
    # Without its own photo the card now waits for one.
    assert image_reason(stored) == 'awaiting_content_visual'


def test_a_prepared_card_still_bound_to_a_scene_is_held(store):
    key, _ = store.upsert(PARKING, AT.isoformat())
    queue_item(store, {**PARKING, 'id': key, 'revision': 1}, 'news', AT, AT)
    card = bind_scene(store, key)
    items = {i['id']: i for i in store.items()}
    assert image_reason(card, items) == 'generated_scene_retired'
    assert image_reason({**card, 'status': 'published'}, items) is None
    result = publish_one(store, AT + timedelta(minutes=5), 'https://example.org/', assets_for(store),
                         adapter=adapter(), require_visual_review=True)
    assert result == {'status': 'generated_scene_retired'}
    assert 'generated_scene_retired' in STATUSES and 'generated_scene_retired' not in FAILURES
    assert next(p for p in store.posts() if p['item_id'] == key)['status'] == 'prepared'


def test_a_source_photo_card_is_not_held():
    card = {'status': 'prepared', 'illustration_keys': {}, 'source_photo_keys': {'0': 'c' * 24},
            'visual_review': {'images': {'0': 'd' * 64}}}
    assert not generated_scene(card) and image_reason(card) is None


@pytest.mark.parametrize('enabled', [False, True])
def test_a_story_of_a_published_scene_card_is_never_picked(store, monkeypatch, enabled):
    monkeypatch.setattr('seferihisar.illustrations.GENERATED_SCENES_ENABLED', enabled)
    # Isolate story selection from the unrelated source-freshness refresh.
    monkeypatch.setattr('seferihisar.schedule.prepare', lambda *args, **kwargs: None)
    key, _ = store.upsert(PARKING, AT.isoformat())
    queue_item(store, {**PARKING, 'id': key, 'revision': 1}, 'news', AT, AT)
    parent = bind_scene(store, key)
    payload = json.loads(store.rows('SELECT payload FROM posts WHERE id=?', (parent['id'],))[0]['payload'])
    payload['published_at'] = (AT - timedelta(hours=2)).isoformat()
    with store.db:
        store.db.execute("UPDATE posts SET status='published',payload=? WHERE id=?",
                         (json.dumps(payload, ensure_ascii=False), parent['id']))
    prepare_story_jobs(store, assets_for(store))
    story = next(p for p in store.posts() if p['id'] == digest(parent['id'] + ':story:0'))
    assert story['status'] == 'prepared' and generated_scene(story) is not enabled
    api = adapter()
    result = publish_one(store, AT + timedelta(minutes=5), 'https://example.org/', assets_for(store),
                         story=True, adapter=api)
    # Off: the story is not even selected. On (old behaviour): it was selected.
    assert (result == {'status': 'empty'}) is not enabled
    assert api.call.call_count == 0
    assert next(p for p in store.posts() if p['id'] == story['id'])['status'] == 'prepared'
