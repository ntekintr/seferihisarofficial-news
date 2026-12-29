"""Owner decision, 29 Dec 2026: hold the Hamsi Festivali card made from one reel."""
from datetime import timedelta

import pytest

from seferihisar import publication_policy
from seferihisar.instagram import publish_one
from seferihisar.publication_policy import owner_exclusion, post_reason
from seferihisar.schedule import prepare
from seferihisar.timeliness import publication_reason
from test_automatic_publication import api

REEL = 'https://www.instagram.com/reel/DhgOPv0B9p-/'


def story(at, url=REEL):
    return {'kind': 'news', 'category': 'festival', 'identity': url.rstrip('/'), 'url': url, 'sources': [url],
            'source_id': 'instagram-life', 'source_name': 'SeferihisarLife Instagram',
            'title': 'Seferihisar’da 6. Hamsi Festivali coşkusu',
            'description': 'Seferihisar Kapalı Pazar Yeri’nde düzenlenen Hamsi Festivali binlerce kişiyi buluşturdu. '
                           'Vatandaşlara 5 ton hamsi dağıtıldı.',
            'published_at': (at - timedelta(hours=1)).isoformat()}


@pytest.mark.parametrize('value', [
    {'kind': 'news', 'url': REEL},
    {'kind': 'news', 'sources': [REEL]},
    {'kind': 'news', 'source_urls': ['https://www.instagram.com/p/DhgOPv0B9p-']},
])
def test_the_reel_is_held_as_item_card_and_story(value):
    assert owner_exclusion(value) == 'owner_excluded'


@pytest.mark.parametrize('url', [
    'https://www.instagram.com/p/DhevAfNpeVQ/',          # another outlet's festival story
    'https://www.instagram.com/reel/DhgOPv0B9p-x/',      # a longer, different code
    'https://www.seferihisarlife.com/hamsi-festivali',
])
def test_other_stories_about_the_festival_stay_open(at, url):
    assert owner_exclusion(story(at, url)) is None


def test_no_card_is_prepared_from_the_reel(store, at):
    store.upsert(story(at), at.isoformat())
    prepare(store, at)
    assert publication_reason(story(at), at) == 'owner_excluded'
    assert not [p for p in store.posts() if p['status'] == 'prepared']


def test_a_card_prepared_before_the_decision_is_stopped(store, at, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(publication_policy, 'HELD_MEDIA', frozenset())
        key, _ = store.upsert(story(at), at.isoformat())
        prepare(store, at)
        queued = [p for p in store.posts() if p.get('item_id') == key]
        assert queued and all(p['status'] == 'prepared' for p in queued)
    later, adapter = at + timedelta(minutes=5), api()
    for post in queued:
        assert post_reason(store, post, later) == 'owner_excluded'
        assets = {post['id']: {'feed': ['media/x/feed-1.jpg'], 'story': ['media/x/story-1.jpg']}}
        result = publish_one(store, later, 'https://example.org/', assets, adapter=adapter, target_id=post['id'])
        assert result['status'] != 'published'
    adapter.container.assert_not_called()
    prepare(store, later)
    assert all(p['status'] == 'blocked_source' for p in store.posts() if p.get('item_id') == key)
