"""25 Dec 2026: the publisher erased the photo credit, so no photo card went out.

Research prints "Fotoğraf: <kaynak>" and seals the caption in the visual review.
`prepare()` runs again right before publishing and rebuilt the caption without
that line: every card with a photograph failed as `visual_review_missing`.
"""
import json
from contextlib import closing

import pytest

from seferihisar.domain import parse_date
from seferihisar.media_caption import photo_credit_caption
from seferihisar.schedule import queue_item
from seferihisar.store import Store
from seferihisar.visual_gate import review, valid_review

AT = parse_date('2026-12-25T12:00:00+03:00')
URL = 'https://www.example.com/kar-kureme-calismasi'


@pytest.fixture
def card(tmp_path):
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        store.upsert({'kind': 'news', 'category': 'news', 'source_id': 'ornek', 'source_name': 'Örnek Haber', 'url': URL,
                      'identity': URL, 'sources': [URL], 'title': 'Seferihisar’da kar küreme çalışması sürüyor',
                      'description': 'Ekipler gece boyunca köy yollarında kar küreme çalışması yaptı.',
                      'published_at': '2026-12-25T09:00:00+03:00'}, AT.isoformat())
        item = store.items()[0]
        queue_item(store, item, 'news', AT, AT)
        yield store, item


def seal(store, **changes):
    post = store.posts()[0]
    post.update(changes)
    post['visual_review'] = review(post, {})
    payload = {k: v for k, v in post.items() if k not in ('status', 'container_id', 'media_id')}
    with store.db:
        store.db.execute('UPDATE posts SET payload=? WHERE id=?', (json.dumps(payload, ensure_ascii=False), post['id']))
    return post


def test_the_publishers_refresh_keeps_the_credit_and_the_review(card):
    store, item = card
    caption = photo_credit_caption(store.posts()[0]['caption'], 'Örnek Haber')
    assert '\nFotoğraf: Örnek Haber' in caption
    seal(store, source_photo_keys={'0': 'a' * 24}, caption=caption)
    for _ in range(2):
        queue_item(store, item, 'news', AT, AT)
        fresh = store.posts()[0]
        assert fresh['caption'] == caption and valid_review(fresh)


def test_a_card_without_a_photograph_keeps_no_credit(card):
    store, item = card
    plain = store.posts()[0]['caption']
    seal(store, caption=photo_credit_caption(plain, 'Örnek Haber'))
    queue_item(store, item, 'news', AT, AT)
    assert store.posts()[0]['caption'] == plain


def test_a_changed_text_still_invalidates_the_review(card):
    store, item = card
    caption = photo_credit_caption(store.posts()[0]['caption'], 'Örnek Haber')
    seal(store, source_photo_keys={'0': 'a' * 24}, caption=caption)
    queue_item(store, {**item, 'description': 'Ekipler bugün bütün yolları ulaşıma açtı.'}, 'news', AT, AT)
    fresh = store.posts()[0]
    assert '\nFotoğraf: Örnek Haber' in fresh['caption'] and not valid_review(fresh)
