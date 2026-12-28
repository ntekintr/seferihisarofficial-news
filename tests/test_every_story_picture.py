"""28 Dec 2026, owner: "Biz o içeriğe ait görselleri mutlaka almalıyız".

Of 75 Seferihisar items in a week 7 went out; most cleared cards waited for a
photograph their own source had published.
"""
import io
import json
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from PIL import Image

from seferihisar import instagram_source_photos as photos
from seferihisar.schedule import blocked_sources, source_current
from seferihisar.source_photo_data import validate_evidence
from seferihisar.source_photos import SourcePhotos, cleaned_photo, feed_pictures
from seferihisar.store import Store
from seferihisar.visual_match import MatchRejected
from test_instagram_album_photos import FESTIVAL, bound, build, cdn, client, post, slide  # noqa: F401
from test_real_photo_first import AT, add

SOURCES = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
PAPER = SOURCES['ege-telgraf']
URL = 'https://www.egetelgraf.com/seferihisarda-kiyi-temizligi'
PHOTO = 'https://egetelgrafcom.teimg.com/crop/1280x720/egetelgraf-com/uploads/2026/12/kiyi.webp'
LIFE = SOURCES['instagram-life']


def entry(link=URL, picture=PHOTO, mime='image/jpeg'):
    return (f'<item><title>Seferihisar’da kıyı temizliği yapıldı</title><link>{link}</link>'
            f'<enclosure url="{picture}" type="{mime}"/></item>')


def feed(*entries):
    return '<rss version="2.0"><channel>' + ''.join(entries or (entry(),)) + '</channel></rss>'


def story(**changes):
    return {'kind': 'news', 'source_id': 'ege-telgraf', 'url': URL, 'title': 'Seferihisar’da kıyı temizliği yapıldı',
            'description': 'Gönüllüler sahilde atık topladı.', **changes}


def test_a_feed_names_the_picture_of_its_own_article():
    assert feed_pictures(feed(entry(URL + '-2', PHOTO.replace('kiyi', 'baska')), entry()), story(), PAPER) == [PHOTO]


@pytest.mark.parametrize('xml', [
    feed(entry(URL + '-baska')), feed(entry(), entry()), feed(entry(mime='video/mp4')), 'not a feed', '',
    feed(entry(picture='https://cdn.example/kiyi.jpg')),
    feed(entry(picture=PHOTO.replace('egetelgraf-com', 'baska-gazete-com'))),
    feed(entry(picture=PHOTO.replace('kiyi.webp', 'site-logo.webp'))),
])
def test_no_other_picture_is_ever_taken_from_a_feed(xml):
    assert feed_pictures(xml, story(), PAPER) == []


def test_a_story_that_calls_its_picture_archival_takes_none():
    assert feed_pictures(feed(), story(description='Arşiv fotoğrafı.'), PAPER) == []


def test_gundems_declared_picture_is_read_once_and_not_its_thumbnail():
    source = SOURCES['seferihisar-gundem']
    url = 'https://www.seferihisargundem.com/haber/kiyi.html'
    picture = 'https://www.seferihisargundem.com/images/haberler/2026/12/kiyi-1659.jpg'
    xml = ('<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item><title>Kıyı</title>'
           f'<link>{url}</link><image>{picture}</image><media:content url="{picture}" type="image/jpeg"/>'
           f'<media:thumbnail>{picture.replace(".jpg", "-t.jpg")}</media:thumbnail></item></channel></rss>')
    assert feed_pictures(xml, story(source_id=source['id'], url=url), source) == [picture]


def picture_bytes(size=(1280, 720)):
    out = io.BytesIO()
    Image.new('RGB', size, '#456789').save(out, 'JPEG')
    return out.getvalue()


def refused(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError('refused', response=response)


def paper(store, tmp_path, monkeypatch, page):
    """The article page answers `page`; the feed and its photo host stay open."""
    monkeypatch.setenv('SOURCE_PHOTOS_ENABLED', 'true')
    monkeypatch.setattr('seferihisar.source_photos.public_url', lambda url: True)
    row = add(store, PAPER, 'kiyi', 'Seferihisar’da kıyı temizliği yapıldı')
    link = row['url']

    def get(url):
        if url == PAPER['url']:
            return feed(entry(link)), url
        raise page
    fetcher = Mock(get=Mock(side_effect=get), image=Mock(side_effect=lambda url: (picture_bytes(), url)))
    return row, fetcher, SourcePhotos(store, AT, tmp_path / 'photos', [PAPER], fetcher=fetcher)


@pytest.mark.parametrize('page', [refused(403), requests.Timeout(), ValueError('Article canonical mismatch')])
def test_a_page_that_cannot_be_read_no_longer_loses_the_picture(tmp_path, monkeypatch, page):
    check = Mock()
    monkeypatch.setattr('seferihisar.source_photos.validate_news_photo', check)
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        row, _, manager = paper(store, tmp_path, monkeypatch, page)
        assert manager.article_image(row)
        evidence = json.loads(store.rows('SELECT payload FROM source_photos')[0]['payload'])
        assert evidence['image_url'] == PHOTO and evidence['source_url'] == row['url']
        assert check.call_args.args[1] == 'article_photo' and manager.stats['from_feed'] == 1


@pytest.mark.parametrize('status', [404, 410])
def test_a_removed_article_gets_no_picture_from_the_feed(tmp_path, monkeypatch, status):
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        row, fetcher, manager = paper(store, tmp_path, monkeypatch, refused(status))
        assert manager.article_image(row) is None
        fetcher.image.assert_not_called()


def test_a_lettered_feed_picture_is_not_held_as_the_articles_own(tmp_path, monkeypatch):
    monkeypatch.setattr('seferihisar.source_photos.validate_news_photo', Mock(side_effect=MatchRejected()))
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        row, _, manager = paper(store, tmp_path, monkeypatch, refused(403))
        assert manager.article_image(row) is None and not store.rows('SELECT * FROM source_photos')


def test_one_unreadable_page_does_not_stop_the_papers_other_news(tmp_path):
    item = story(category='municipality', published_at=AT.isoformat(), last_seen=AT.isoformat(),
                 description='Seferihisar Belediyesi ekipleri ve gönüllüler Sığacık sahilinde kıyı temizliği yaptı. '
                             'Çalışmada toplanan atıklar geri dönüşüme gönderildi.')
    event = {**item, 'kind': 'event', 'status': 'scheduled', 'time_known': True,
             'start': (AT + timedelta(days=2)).isoformat(), 'end': (AT + timedelta(days=2, hours=1)).isoformat()}
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        def after(code):
            with store.db:
                store.db.execute('INSERT INTO runs(started_at,finished_at,errors) VALUES(?,?,?)',
                                 (AT.isoformat(), AT.isoformat(), json.dumps([{'source_id': 'ege-telgraf', 'code': code}])))
            failed = blocked_sources(store)
            return source_current(item, AT, failed), source_current(event, AT, failed)
        assert source_current(event, AT, set())
        assert after('detail_http_403') == (True, False)
        # The whole source unread, or its list: nothing of it is current.
        assert after('source_timeout') == (False, False)
        assert after('listing_http_403') == (False, False)
        stale = {**item, 'last_seen': (AT - timedelta(minutes=61)).isoformat()}
        assert not source_current(stale, AT, {'ege-telgraf:event'})


def test_a_reels_own_cover_reaches_the_card_after_the_strict_check(store, tmp_path, at, monkeypatch, build):
    data = post(at, media_type='VIDEO', media_url='https://scontent.cdninstagram.com/v/clip.mp4', thumbnail_url=cdn(1))
    data['media']['data'][0]['permalink'] = 'https://www.instagram.com/reel/DhevAfNpeVQ/'
    data['username'] = LIFE['instagram_username']
    items, index, found, _, images = build(data, source=LIFE)
    assert index['checks'][0]['status'] == 'available' and '.mp4' not in str(images.get.call_args_list)
    validate_evidence(index['photos'][0])
    from test_instagram_album_photos import PAPER as module_paper  # `bound` uses that module's source
    assert module_paper['id'] != LIFE['id']
    monkeypatch.setattr('test_instagram_album_photos.PAPER', LIFE)
    _, _, assigned, check = bound(store, tmp_path, at, monkeypatch, found, items, [None])
    assert list(assigned) == [0] and check.call_args.args[1] == 'article_photo'


def test_a_video_without_a_cover_downloads_nothing(at, build):
    _, index, _, _, images = build(post(at, media_type='VIDEO', media_url=cdn(1)))
    assert index['checks'][0]['status'] == 'no_single_photo'
    images.get.assert_not_called()


def test_held_stories_spend_no_photo_read(at, build):
    appeal = 'Seferihisar’da GARİP isimli oğlumuza yuva arıyoruz\nSeferihisar barınağından sahiplenmek için 0532 111 22 33'
    items, index, _, _, images = build(post(at, appeal, media_type='IMAGE', media_url=cdn(1)))
    assert items and not index['checks']
    images.get.assert_not_called()


def test_the_covers_and_slides_are_asked_in_the_one_optional_read(at, monkeypatch):
    from seferihisar import instagram_sources as captions
    from test_instagram_sources import Session
    monkeypatch.setattr(captions, 'safe_url', lambda url, hosts: url)
    session = Session({'business_discovery': {'username': LIFE['instagram_username'], 'media': {'data': []}}})
    photos.read_photo_account(LIFE, 'private-test-key', '987654321', 'v26.0', session)
    assert len(session.calls) == 1
    assert ',thumbnail_url,children{id,media_type,media_url}' in session.calls[0][1]['params']['fields']


def test_gundems_607_pixel_photographs_are_accepted_but_small_ones_are_not():
    assert cleaned_photo(picture_bytes((607, 360)))
    for size in ((599, 360), (479, 640), (1280, 299)):
        with pytest.raises(ValueError, match='dimensions'):
            cleaned_photo(picture_bytes(size))


@pytest.mark.parametrize('values,passes', [
    ({'building': .21, 'empty_hall': .24}, True), ({'nature': .19}, True), ({'portrait': .2, 'blank': .189}, True),
    ({'objects': .17}, False), ({'building': .21, 'logo': .205}, False), ({'food': .22, 'flyer': .25}, False),
    ({'nature': .22, 'illustration': .215}, False),
])
def test_an_articles_own_picture_only_has_to_be_a_photograph(values, passes):
    from seferihisar.visual_match import PHOTO_LABELS, occasion_accepted
    scored = {**dict.fromkeys(PHOTO_LABELS, .1), **values}
    assert occasion_accepted(scored, 'article_photo') is passes
    # A topic story still needs its own evidence: a building is no festival.
    assert not occasion_accepted(scored, 'festival')


@pytest.mark.parametrize('caption,title', [
    ('Karadeniz’den Ege’ye kardeşlik ezgileri: Seferihisar’da 6. Hamsi Festivali coşkusu! Binlerce kişi buluştu.',
     'Karadeniz’den Ege’ye kardeşlik ezgileri: Seferihisar’da 6. Hamsi Festivali coşkusu'),
    ('Seferihisarspor deplasmanda kazandı: 0-1. Takımımız üç puan aldı.', 'Seferihisarspor deplasmanda kazandı: 0-1'),
    ('Seferihisar’da şenlik tarihi 24.12.2026. Herkes davetli.', 'Seferihisar’da şenlik tarihi 24.12.2026'),
])
def test_an_ordinal_before_a_name_does_not_end_the_headline(caption, title):
    from seferihisar.instagram_sources import caption_title
    assert caption_title(caption) == title
