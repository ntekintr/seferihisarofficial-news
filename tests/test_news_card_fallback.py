"""Owner, 13 Dec 2026: a story without any verified picture goes out as the
branded, photo-free news card after a bounded wait; a real picture still wins."""
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from PIL import Image

from seferihisar.domain import parse_date
from seferihisar.instagram import publish_one
from seferihisar.pipeline import _export
from seferihisar.schedule import queue_item
from seferihisar.visual_gate import review
from seferihisar.visual_policy import (NEWS_CARD_AFTER, content_image, image_reason, news_card,
                                       summary)

AT = parse_date('2026-12-13T09:00:00+03:00')


def news_item(source, title='Seferihisar’da yeni park açıldı'):
    url = source['url'].rstrip('/') + '/synthetic-park'
    return {'kind': 'news', 'category': 'news', 'title': title,
            'description': 'Seferihisar’da yeni parkın açıldığı belediye tarafından duyuruldu. '
                           'Park vatandaşların kullanımına açıldı.',
            'source_id': source['id'], 'source_name': source['name'], 'url': url, 'sources': [url],
            'published_at': AT.isoformat()}


def queued(store, source, kind='news'):
    store.upsert(news_item(source), AT.isoformat())
    item = store.items()[0]
    queue_item(store, item, kind, AT, AT)
    return item


class Pages:
    """Serves the exported Pages directory like GitHub Pages would."""

    def __init__(self, root):
        self.root = root
        self.session = Mock()
        self.session.get.side_effect = self.get
        self.session.head.return_value = SimpleNamespace(status_code=200, headers={'Content-Type': 'image/jpeg'})

    def get(self, url, **kwargs):
        path = self.root / urlsplit(url).path.lstrip('/')
        kind = 'application/json' if path.suffix == '.json' else 'image/jpeg'
        response = Mock(status_code=200 if path.exists() else 404, headers={'Content-Type': kind})
        response.iter_content.return_value = [path.read_bytes()] if path.exists() else []
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response


def test_two_hours_is_the_documented_wait():
    assert NEWS_CARD_AFTER == timedelta(hours=2)
    policy = summary(Mock(posts=Mock(return_value=[])))
    assert policy['information_card_publishable'] is True and policy['news_card_after_minutes'] == 120
    assert policy['generated_article_scene'] is False and policy['unrelated_filler_allowed'] is False


def test_a_photo_free_story_waits_two_hours_then_its_reviewed_card_may_go_out(store, source, tmp_path):
    item = queued(store, source)
    _export(store, tmp_path / 'public', [source], AT)
    post = store.posts()[0]
    proof = post['visual_review']
    # The card is reviewed like any other cover: content summary and real JPEG bytes.
    assert proof['images'] == {} and proof['assets'] and proof['references'] == {item['id']: 1}
    items = {i['id']: i for i in store.items()}
    assert image_reason(post, items, AT + timedelta(minutes=30)) == 'awaiting_content_visual'
    assert image_reason(post, items, AT + NEWS_CARD_AFTER - timedelta(seconds=1)) == 'awaiting_content_visual'
    assert image_reason(post, items, AT + NEWS_CARD_AFTER) is None
    with Image.open(tmp_path / 'public' / next(iter(proof['assets']))) as card:
        assert card.size in ((1080, 1350), (1080, 1920))


def test_the_card_goes_through_the_deployed_pixel_check_and_the_claim(store, source, tmp_path, monkeypatch):
    queued(store, source)
    public = tmp_path / 'public'
    _export(store, public, [source], AT)
    post = store.posts()[0]
    assets = {post['id']: {fmt: sorted(p for p in post['visual_review']['assets'] if f'/{fmt}-' in p)
                           for fmt in ('feed', 'story')}}
    pages = Pages(public)
    api = Mock()
    api.enabled.return_value = True
    api.account = '1234'
    api.session = pages.session
    api.container.return_value = 'container-1'
    api.call.return_value = {'id': 'media-1'}
    early = AT + timedelta(minutes=45)
    monkeypatch.setattr('seferihisar.domain.now', lambda: early)
    assert publish_one(store, early, 'https://example.org/', assets, adapter=api,
                       require_visual_review=True)['status'] == 'awaiting_content_visual'
    api.container.assert_not_called()
    later = AT + NEWS_CARD_AFTER + timedelta(minutes=5)
    monkeypatch.setattr('seferihisar.domain.now', lambda: later)
    monkeypatch.setattr('seferihisar.visual_gate.now', lambda: later)
    # The next research run saw the source again; the publisher's export keeps the proof.
    store.upsert(news_item(source), (later - timedelta(minutes=10)).isoformat())
    public = tmp_path / 'publisher'
    _export(store, public, [source], later - timedelta(minutes=10))
    pages.root = public
    result = publish_one(store, later, 'https://example.org/', assets, adapter=api, require_visual_review=True)
    assert result['status'] == 'published'
    # A photo-free card never carries Meta's AI label.
    assert api.container.call_args.kwargs.get('ai_generated') is False


def test_a_tampered_card_is_not_approved_by_the_wait(store, source, tmp_path):
    queued(store, source)
    _export(store, tmp_path / 'public', [source], AT)
    post = store.posts()[0]
    later = AT + NEWS_CARD_AFTER
    changed = {**post, 'caption': post['caption'] + ' Ek cümle.'}
    assert image_reason(changed, at=later) == 'awaiting_content_visual'
    assert image_reason({**post, 'visual_review': {**post['visual_review'], 'assets': {}}}, at=later) == 'awaiting_content_visual'
    assert image_reason({key: value for key, value in post.items() if key != 'visual_review'}, at=later) == 'awaiting_content_visual'


@pytest.mark.parametrize('field', ['source_photo_keys', 'illustration_keys'])
def test_a_picture_still_under_review_is_never_swapped_for_a_card(store, source, field):
    queued(store, source)
    post = store.posts()[0]
    post[field] = {'0': 'a' * 24}
    post['visual_review'] = review(post, {})
    post['visual_review']['assets'] = {f"media/{post['visual_review']['edition']}/feed-1.jpg": 'ab:' * 31 + 'ab'}
    assert not news_card(post, AT + timedelta(days=1))
    assert image_reason(post, at=AT + timedelta(days=1)) == 'awaiting_content_visual'


@pytest.mark.parametrize('kind', ['reminder_3d', 'reminder_day', 'weekly', 'monthly'])
def test_reminders_and_calendars_keep_waiting_for_a_picture(store, source, kind):
    queued(store, source)
    post = {**store.posts()[0], 'kind': kind}
    post['visual_review'] = review(post, {})
    post['visual_review']['assets'] = {f"media/{post['visual_review']['edition']}/feed-1.jpg": 'ab:' * 31 + 'ab'}
    assert image_reason(post, at=AT + timedelta(days=1)) == 'awaiting_content_visual'


def test_a_real_picture_found_later_still_wins_and_keeps_the_search_order(store, source, tmp_path):
    queued(store, source)
    _export(store, tmp_path / 'public', [source], AT)
    card = store.posts()[0]
    assert news_card(card, AT + NEWS_CARD_AFTER) and not content_image(card)
    photo = {**card, 'source_photo_keys': {'0': 'c' * 24}}
    photo['visual_review'] = {**review(photo, {0: tmp_path / 'public' / next(iter(card['visual_review']['assets']))}),
                              'assets': card['visual_review']['assets']}
    assert content_image(photo) and not news_card(photo, AT + NEWS_CARD_AFTER)
    # Preparation order: the card-ready draft without a picture is searched first.
    assert sorted([photo, card], key=content_image)[0] is card


def reviewed(post):
    post['visual_review'] = review(post, {})
    post['visual_review']['assets'] = {f"media/{post['visual_review']['edition']}/feed-1.jpg": 'ab:' * 31 + 'ab'}
    return post


def test_a_summary_cut_mid_word_is_not_published_as_a_text_card(store, source):
    queued(store, source)
    post = store.posts()[0]
    later = AT + NEWS_CARD_AFTER
    assert news_card(reviewed(dict(post)), later)
    # 13 Dec 2026: a SeferihisarLife feed excerpt ended "...makamında ağırland".
    cut = {**post, 'slides': [{**post['slides'][0], 'body': 'Öğrenciler Başkan Vekili tarafından makamında ağırland'}]}
    assert not news_card(reviewed(cut), later)
    assert image_reason(cut, at=later) == 'awaiting_content_visual'


@pytest.mark.parametrize('category,allowed', [('outage', True), ('public', True), ('transport', True),
                                              ('concert', False), ('event', False), ('theatre', False)])
def test_only_public_service_announcements_may_use_the_text_card(store, source, category, allowed):
    queued(store, source)
    post = reviewed({**store.posts()[0], 'kind': 'announcement', 'category': category})
    assert news_card(post, AT + NEWS_CARD_AFTER) is allowed


def test_published_claims_are_untouched(store, source):
    queued(store, source)
    post = store.posts()[0]
    for status in ('published', 'publishing', 'uncertain'):
        assert image_reason({**post, 'status': status}, at=AT) is None
