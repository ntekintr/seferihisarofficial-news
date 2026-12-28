"""28 Dec 2026: an album of clean photographs, and news outside the reviewed topics, still had no photo."""
import io
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from seferihisar import instagram_source_photos as photos
from seferihisar import instagram_sources as captions
from seferihisar.instagram_sources import SourceReadError
from seferihisar.schedule import queue_item
from seferihisar.source_photos import SourcePhotos, binding_reason, photo_subject
from seferihisar.visual_gate import review, valid_review
from seferihisar.visual_match import MatchRejected, MatchUnavailable

PAPER = {**next(s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))
                if s['id'] == 'instagram-olusum-haber')}
FESTIVAL = ('Seferihisar’da Hamsi Festivali coşkusu\nSeferihisar Karadenizliler Derneği tarafından bu yıl 6’ncısı düzenlenen '
            'Seferihisar Hamsi Festivali, vatandaşların katılımıyla gerçekleştirildi.')
RESCUE = ('Sahil Güvenlik ekipleri, sürüklenen özel teknedeki iki kişiyi kurtardı\nEkipler, müdahalenin ardından tekneyi '
          'Seferihisar’daki Sığacık Sahil Güvenlik İskelesi’ne götürdü.')


def cdn(number):
    return f'https://scontent-ams2-1.cdninstagram.com/v/slide{number}.jpg?oh=SIGNATURE'


def slide(number, kind='IMAGE'):
    return {'id': str(17900000000000000+number), 'media_type': kind, 'media_url': cdn(number)}


def post(at, caption=FESTIVAL, **media):
    return {'username': 'olusumhaber', 'media': {'data': [{'id': '17800000000000001', 'caption': caption,
            'permalink': 'https://www.instagram.com/p/DhevAfNpeVQ/', 'timestamp': at.isoformat(), **media}]}}


def album(at, *slides, caption=FESTIVAL):
    return post(at, caption, media_type='CAROUSEL_ALBUM', media_url=cdn(0), children={'data': list(slides)})


def picture(number):
    stream = io.BytesIO()
    Image.new('RGB', (1080, 1350), (20*number, 90, 140)).save(stream, 'JPEG')
    return stream.getvalue()


def client(broken=()):
    def get(url, **kwargs):
        number = int(url.split('slide')[1].split('.')[0])
        response = Mock(status_code=404 if number in broken else 200, headers={'Content-Type': 'image/jpeg'})
        response.iter_content.return_value = [picture(number)]
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response
    return Mock(get=Mock(side_effect=get))


@pytest.fixture
def build(tmp_path, at, monkeypatch):
    monkeypatch.setattr(photos, 'safe_url', lambda url, hosts: url)

    def run(data, *, source=PAPER, broken=()):
        items = captions.caption_items(data, source, at)
        path = tmp_path/'public.json'
        path.write_text(json.dumps({'schema_version': 1, 'generated_at': at.isoformat(), 'items': items, 'health': [
            {'source_id': source['id'], 'checked_at': at.isoformat(), 'status': 'ok', 'code': None, 'parsed': len(items)}]}), encoding='utf8')
        monkeypatch.setattr(photos, 'read_account', Mock(return_value=data))
        images = client(broken)
        index, blobs = photos.build(path, [source], at, graph=Mock(), images=images)
        (tmp_path/'photos').mkdir(exist_ok=True)
        for sha, image in blobs.items():
            (tmp_path/'photos'/(sha.replace(':', '')+'.jpg')).write_bytes(image)
        (tmp_path/'photos.json').write_text(json.dumps(index), encoding='utf8')
        found, checks = photos.consume_photos(path, [source], at)
        return items, index, found, checks, images
    return run


def test_the_festival_album_gives_its_slides_in_order(build):
    items, index, found, checks, images = build(album(items_at(), *(slide(n) for n in range(1, 8))))
    assert index['checks'] == [{'source_id': PAPER['id'], 'status': 'available'}]
    assert [p['media_id'] for p in index['photos']] == [slide(n)['id'] for n in range(1, 5)]  # First four only.
    assert checks['available'] == 1 and len(found[items[0]['url']]) == 4
    assert 'SIGNATURE' not in json.dumps(index) and 'media_url' not in json.dumps(index)


def items_at():
    from seferihisar.domain import parse_date
    return parse_date('2026-10-10T10:00:00+03:00')


def bound(store, tmp_path, at, monkeypatch, found, items, verdicts):
    store.upsert(items[0], at.isoformat())
    item = store.items()[0]
    queue_item(store, item, 'news', at, at)
    card = store.posts()[0]
    monkeypatch.setenv('ILLUSTRATIONS_ENABLED', 'true')
    check = Mock(side_effect=verdicts)
    monkeypatch.setattr('seferihisar.source_photos.validate_news_photo', check)
    manager = SourcePhotos(store, at, tmp_path/'materialized', [PAPER], instagram_photos=found)
    return item, card, manager.for_post(card, {item['id']: item}), check


def test_the_lettered_cover_is_refused_and_the_next_clean_slide_is_used(store, tmp_path, at, monkeypatch, build):
    items, _, found, _, _ = build(album(at, slide(1), slide(2), slide(3)))
    item, card, assigned, check = bound(store, tmp_path, at, monkeypatch, found, items, [MatchRejected(), None])
    assert list(assigned) == [0] and check.call_count == 2
    payload = json.loads(store.rows('SELECT payload FROM source_photos')[0]['payload'])
    assert payload['media_id'] == slide(2)['id']
    card['visual_review'] = review(card, assigned, {item['id']: item})
    assert valid_review(card) and binding_reason(store, card, {item['id']: item}, at) is None


def test_an_album_of_lettered_cards_gives_no_photo(store, tmp_path, at, monkeypatch, build):
    items, _, found, _, _ = build(album(at, slide(1), slide(2)))
    _, card, assigned, _ = bound(store, tmp_path, at, monkeypatch, found, items, [MatchRejected(), MatchRejected()])
    assert not assigned and not card.get('source_photo_keys') and not store.rows('SELECT * FROM source_photos')


def test_a_missing_checker_never_falls_through_to_another_slide(store, tmp_path, at, monkeypatch, build):
    items, _, found, _, _ = build(album(at, slide(1), slide(2)))
    _, _, assigned, check = bound(store, tmp_path, at, monkeypatch, found, items, [MatchUnavailable(), None])
    assert not assigned and check.call_count == 1


def test_video_slides_are_skipped_and_one_broken_slide_does_not_lose_the_album(at, build):
    items, index, found, _, images = build(album(at, slide(1, 'VIDEO'), slide(2), slide(3)), broken=(2,))
    assert [p['media_id'] for p in index['photos']] == [slide(3)['id']] and len(found[items[0]['url']]) == 1
    assert images.get.call_count == 2


def test_every_permitted_accounts_album_is_read_with_the_strict_check(store, tmp_path, at, monkeypatch, build):
    # 28 Dec 2026, owner: "Biz o içeriğe ait görselleri mutlaka almalıyız".
    source = {k: v for k, v in PAPER.items() if k != 'photo_check'}
    items, index, found, _, _ = build(album(at, slide(1), slide(2)), source=source)
    assert index['checks'][0]['status'] == 'available' and len(index['photos']) == 2
    monkeypatch.setitem(globals(), 'PAPER', source)
    _, _, assigned, check = bound(store, tmp_path, at, monkeypatch, found, items, [MatchRejected(), None])
    assert list(assigned) == [0] and {c.args[1] for c in check.call_args_list} == {'article_photo'}


def test_an_account_without_photo_permission_is_not_read(at, build):
    _, index, _, _, images = build(album(at, slide(1)), source={**PAPER, 'photos_pending_permission': True})
    assert not index['checks'] and not index['photos']
    images.get.assert_not_called()


def test_news_outside_the_reviewed_topics_is_asked_for_its_own_photo(at, build):
    data = post(at, RESCUE, media_type='IMAGE', media_url=cdn(1))
    items, index, found, _, _ = build(data)
    assert photo_subject(items[0]) == 'article_photo'
    assert index['checks'][0]['status'] == 'available' and len(found) == 1


def test_a_refused_album_field_is_read_once_more_without_it(monkeypatch):
    read = Mock(side_effect=[SourceReadError('instagram_read_failed'), {'username': 'olusumhaber'}])
    monkeypatch.setattr(photos, 'read_account', read)
    assert photos.read_photo_account(PAPER, 'k', '123456789', 'v25.0', Mock()) == {'username': 'olusumhaber'}
    assert [c.kwargs.get('albums') for c in read.call_args_list] == [True, None]


@pytest.mark.parametrize('code', ['instagram_token_expired', 'instagram_permission_required', 'instagram_rate_limited'])
def test_an_access_problem_is_never_asked_twice(monkeypatch, code):
    read = Mock(side_effect=SourceReadError(code))
    monkeypatch.setattr(photos, 'read_account', read)
    with pytest.raises(SourceReadError):
        photos.read_photo_account(PAPER, 'k', '123456789', 'v25.0', Mock())
    assert read.call_count == 1


def test_a_repeated_slide_is_exported_once(at, build):
    first = slide(1)
    items, index, found, checks, _ = build(album(at, first, {**slide(5), 'media_url': cdn(1)}, slide(2)))
    assert len(index['photos']) == 2 and checks['status'] == 'checked'


def test_the_card_never_uses_an_old_album(at, build):
    _, index, _, _, images = build(album(at-timedelta(hours=49), slide(1)))
    assert not index['checks'] and not index['photos']
    images.get.assert_not_called()
