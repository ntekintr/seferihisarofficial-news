"""Meta's AI info label on posts that show a generated illustration (3 Dec 2026).

Owner, 3 Dec 2026: "Tamam etiket ile başla". The Content Publishing API's
`is_ai_generated` parameter (changelog 22 Jun 2026) is set on feed containers;
on a carousel only the parent carries it, because Meta rejects it on children.
"""
import json
from unittest.mock import Mock

import pytest

from seferihisar.instagram import Instagram, ai_generated, publish_one
from seferihisar.schedule import prepare
from tests.test_instagram import adapter, assets_for

IMAGES = ['https://example.org/a.jpg', 'https://example.org/b.jpg']


def api_with(*ids):
    api = Instagram(Mock())
    api.account = '1234'
    api.call = Mock(side_effect=[{'id': value} for value in ids])
    api.wait = Mock()
    return api


def test_single_image_feed_carries_the_label():
    api = api_with('single')
    assert api.container(IMAGES[:1], 'caption', False, ai_generated=True) == 'single'
    assert api.call.call_args.kwargs['is_ai_generated'] == 'true'


def test_carousel_label_is_on_the_parent_only():
    api = api_with('a', 'b', 'parent')
    assert api.container(IMAGES, 'caption', False, ai_generated=True) == 'parent'
    children, parent = api.call.call_args_list[:2], api.call.call_args_list[2]
    assert all('is_ai_generated' not in call.kwargs for call in children)
    assert parent.kwargs['media_type'] == 'CAROUSEL' and parent.kwargs['is_ai_generated'] == 'true'


@pytest.mark.parametrize('images,story,flag', [
    (IMAGES[:1], False, False), (IMAGES, False, False), (IMAGES[:1], True, True), (IMAGES[:1], True, False)])
def test_no_label_without_a_generated_image_or_on_a_story(images, story, flag):
    # Meta documents the label for feed containers; a story keeps its old request.
    api = api_with('a', 'b', 'parent')
    api.container(images, 'caption', story, ai_generated=flag)
    assert all('is_ai_generated' not in call.kwargs for call in api.call.call_args_list)


def test_the_label_follows_the_illustration_binding():
    assert ai_generated({'illustration_keys': {'0': 'scene-key'}})
    assert not ai_generated({'illustration_keys': {}})
    assert not ai_generated({'source_photo_keys': {'0': 'photo-key'}})


def bind(store, keys):
    with store.db:
        for row in store.rows("SELECT id,payload FROM posts WHERE status='prepared'"):
            post = json.loads(row['payload'])
            post['illustration_keys'] = keys
            store.db.execute('UPDATE posts SET payload=? WHERE id=?', (json.dumps(post), row['id']))


@pytest.mark.parametrize('keys,expected', [({'0': 'scene-key'}, True), ({}, False)])
def test_publish_one_passes_the_label_for_an_illustrated_post(store, event, at, keys, expected):
    store.upsert(event, at.isoformat())
    prepare(store, at)
    bind(store, keys)
    api = adapter()
    assert publish_one(store, at, 'https://example.org/', assets_for(store), adapter=api)['status'] == 'published'
    assert api.container.call_args.kwargs['ai_generated'] is expected
