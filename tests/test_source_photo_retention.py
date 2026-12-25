"""25 Dec 2026: 80 photographs of old cards filled the cache on 15 Dec.

For ten days every run read six articles' pictures, saved none and counted them
as "deferred", so no card had a photograph and no feed post went out. A
published photograph's bytes now leave 24 hours after its last delivery, as a
published scene's do. Its evidence stays: no picture appears on two cards.
"""
import json
from datetime import timedelta
from unittest.mock import Mock

import pytest

from seferihisar.domain import digest
from seferihisar.security import validate_state
from seferihisar.source_photo_data import VERSION, key
from seferihisar.source_photos import NoArticleImage, SourcePhotos, candidate_urls, cleaned_photo
from seferihisar.visual_gate import fingerprint

from test_illustration_retention import facebook
from test_source_photos import AT, NEWS, PHOTO, SOURCE, html, manager, raw_photo, seed

BYTES = cleaned_photo(raw_photo((1000, 600)))


def old_card(store, name, status, published_at=None, *, image=BYTES, url=None):
    """A card of another story with its bound photograph."""
    item_id = digest('item ' + name)
    evidence = {'version': VERSION, 'source_id': 'local-paper', 'source_url': 'https://news.example/' + name,
                'image_url': url or 'https://news.example/uploads/' + name + '.jpg', 'title': 'Seferihisar haberi ' + name,
                'published_at': (AT - timedelta(days=9)).isoformat(), 'checked_at': (AT - timedelta(days=9)).isoformat(),
                'subject': 'meeting', 'sha256': fingerprint(image)}
    photo = key(item_id, 1, evidence)
    payload = {'id': digest('post ' + name), 'kind': 'news', 'item_id': item_id, 'source_photo_keys': {'0': photo}}
    if published_at:
        payload['published_at'] = published_at.isoformat()
    with store.db:
        store.db.execute('INSERT INTO source_photos VALUES(?,?,?,?,?)', (photo, item_id, 1, json.dumps(evidence), image))
        store.db.execute('INSERT INTO posts VALUES(?,?,?,?,?,?,?,?,?)',
                         (payload['id'], item_id, 1, 'news', AT.isoformat(), status, json.dumps(payload), None, None))
    return photo, payload['id']


def cached(store, photo):
    return bool(store.rows('SELECT id FROM source_photos WHERE id=?', (photo,)))


def kept_evidence(store, photo):
    return bool(store.rows('SELECT id FROM source_photo_uses WHERE id=?', (photo,)))


def test_a_cache_full_of_published_photographs_makes_room_for_a_new_card(store, tmp_path, monkeypatch):
    item, post = seed(store)
    for index in range(80):
        old_card(store, 'eski-%d' % index, 'published', AT - timedelta(days=5))
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune({item['id']})
    assert photos.stats['released'] == 80
    assert list(photos.for_post(post, {item['id']: item})) == [0] and post['source_photo_keys']
    assert photos.stats['downloaded'] == 1 and photos.stats['cache_full'] == 0
    validate_state(store.path)


@pytest.mark.parametrize('status', ['expired', 'superseded'])
def test_a_card_that_was_never_sent_does_not_hold_its_photograph(store, tmp_path, monkeypatch, status):
    item, post = seed(store)
    for index in range(80):
        old_card(store, 'eski-%d' % index, status)
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune({item['id']} | {digest('item eski-%d' % n) for n in range(80)})
    assert photos.for_post(post, {item['id']: item}) and photos.stats['downloaded'] == 1
    validate_state(store.path)


@pytest.mark.parametrize('age,released', [(timedelta(hours=23, minutes=59), False), (timedelta(hours=24), True)])
def test_bytes_leave_24_hours_after_publication_and_evidence_stays(store, tmp_path, monkeypatch, age, released):
    photo, _ = old_card(store, 'eski', 'published', AT - age)
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune(set())
    assert cached(store, photo) is not released and kept_evidence(store, photo) is released
    validate_state(store.path)


def test_an_uncertain_claim_or_unfinished_facebook_mirror_keeps_the_photograph(store, tmp_path, monkeypatch):
    uncertain, _ = old_card(store, 'belirsiz', 'uncertain', AT - timedelta(days=5))
    mirrored, parent = old_card(store, 'ayna', 'published', AT - timedelta(days=5))
    facebook(store, parent, 'uncertain', AT - timedelta(days=5))
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune(set())
    assert cached(store, uncertain) and cached(store, mirrored) and photos.stats['released'] == 0


@pytest.mark.parametrize('same', ['address', 'pixels'])
def test_a_released_photograph_still_never_appears_on_another_card(store, tmp_path, monkeypatch, same):
    item, post = seed(store)
    if same == 'address':
        photo, _ = old_card(store, 'eski', 'published', AT - timedelta(days=5), url=PHOTO)
    else:
        photo, _ = old_card(store, 'eski', 'published', AT - timedelta(days=5), image=cleaned_photo(raw_photo()))
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune({item['id']})
    assert not cached(store, photo)
    assert photos.for_post(post, {item['id']: item}) == {} and photos.stats['downloaded'] == 0


def test_a_full_cache_reads_no_page_and_says_so(store, tmp_path, monkeypatch):
    item, post = seed(store)
    for index in range(80):
        old_card(store, 'taze-%d' % index, 'published', AT - timedelta(hours=1))
    photos, fetcher = manager(store, tmp_path, monkeypatch)
    photos.prune({item['id']})
    assert photos.for_post(post, {item['id']: item}) == {}
    fetcher.get.assert_not_called()
    fetcher.image.assert_not_called()
    assert photos.stats['cache_full'] == 1 and photos.stats['deferred'] == 0 and photos.reads == 0
    # Room again on the next run: the full cache left no waiting time behind.
    assert not store.rows('SELECT * FROM source_photo_retries')


def test_state_boundary_rejects_altered_evidence(store, tmp_path, monkeypatch):
    old_card(store, 'eski', 'published', AT - timedelta(days=5))
    photos, _ = manager(store, tmp_path, monkeypatch)
    photos.prune(set())
    validate_state(store.path)
    with store.db:
        store.db.execute('UPDATE source_photo_uses SET revision=2')
    with pytest.raises(ValueError, match='fingerprint'):
        validate_state(store.path)


@pytest.mark.parametrize('name', ['Gemini_Generated_Image_1f5b7eff.jpg', 'ChatGPT-Image-24-Ara-2026.png'])
def test_a_publishers_generated_picture_is_not_a_photograph(name):
    generated = 'https://news.example/uploads/' + name
    with pytest.raises(NoArticleImage):
        candidate_urls(html().replace(PHOTO, generated), NEWS['url'], NEWS, SOURCE)
    both = html().replace('</article>', '<img src="' + generated + '"></article>')
    assert candidate_urls(both, NEWS['url'], NEWS, SOURCE) == [PHOTO]
