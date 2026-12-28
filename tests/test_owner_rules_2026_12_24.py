"""Owner, 24 Dec 2026: "PR hazırla, kesinti story'leri paylaşılmasın".

Also on that day: a card may borrow the real photograph of another
Seferihisar source's report of the same story, never one held by the district
rule; Seferihisar Gündem's article photos are read with the feed's identity;
and one article read twice in a run (feed entry, detail page) is one revision.
"""
import ast
import io
import json
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from seferihisar import publication_policy
from seferihisar.district import reason as district_reason
from seferihisar.facebook import publish_outage_story as mirror
from seferihisar.instagram import publish_outage_story
from seferihisar.media_caption import photo_credit_caption
from seferihisar.operations import FAILURES, STATUSES, failed, safe_result, summary, validate_result
from seferihisar.pipeline import run
from seferihisar.publication_policy import OUTAGE_DISABLED, outage_disabled
from seferihisar.same_story import reports
from seferihisar.schedule import prepare
from seferihisar.source_photos import candidate_urls, cleaned_photo
from seferihisar.store import Store

from tests.test_automatic_publication import api
from tests.test_outage_stories import AT, SITE, announce, concert, facebook, outage
from tests.test_real_photo_first import AT as PHOTO_AT, CITY, LOCAL, PHOTO, add, manager, page, road_story


@pytest.fixture(autouse=True)
def production_policy(monkeypatch):
    monkeypatch.setattr('seferihisar.publication_policy.OUTAGE_STORIES_ENABLED', False)


def test_the_production_constant_is_off():
    tree = ast.parse(Path(publication_policy.__file__).read_text(encoding='utf-8'))
    values = [node.value.value for node in tree.body if isinstance(node, ast.Assign)
              and any(getattr(t, 'id', None) == 'OUTAGE_STORIES_ENABLED' for t in node.targets)]
    assert values == [False]


# --- Kesinti story'leri kapalı ------------------------------------------------

def test_a_planned_cut_is_never_queued_published_or_mirrored(store):
    assets = outage(store, AT)
    assert not [p for p in store.posts() if p.get('category') == 'outage']
    adapter = api()
    assert publish_outage_story(store, AT, SITE, assets, adapter)['status'] == OUTAGE_DISABLED
    adapter.container.assert_not_called()
    assert mirror(store, AT, SITE, facebook()) == {'status': OUTAGE_DISABLED}


def test_a_cut_card_queued_before_the_decision_is_retired_with_the_reason(store, monkeypatch):
    monkeypatch.setattr('seferihisar.publication_policy.OUTAGE_STORIES_ENABLED', True)
    outage(store, AT)
    from seferihisar.instagram import prepare_story_jobs
    parent = next(p for p in store.posts() if not p.get('publish_format'))
    prepare_story_jobs(store, {parent['id']: {'story': [f"media/{parent['id']}/story-1.jpg"]}})
    waiting = {p['id'] for p in store.posts() if p['status'] == 'prepared'}
    assert len(waiting) == 2
    monkeypatch.setattr('seferihisar.publication_policy.OUTAGE_STORIES_ENABLED', False)
    prepare(store, AT)
    assert {p['id']: p['status'] for p in store.posts()} == dict.fromkeys(waiting, 'superseded')
    from seferihisar.domain import digest
    held = {r['id']: r['reason'] for r in store.rows('SELECT id,reason FROM withheld')}
    assert all(held.get(digest(key)) == OUTAGE_DISABLED for key in waiting)
    # Retired drafts stay retired: later runs neither revive nor re-queue them.
    prepare(store, AT)
    assert not [p for p in store.posts() if p['status'] in ('prepared', 'blocked_source')]


def test_theatre_and_changed_event_stories_still_go_out(store):
    concert(store, AT)
    announce(store, AT.replace(day=1))
    from datetime import timedelta
    later = AT + timedelta(minutes=30)
    assets = concert(store, later, location='Yeni Sahne')
    adapter = api()
    assert publish_outage_story(store, later, SITE, assets, adapter)['status'] == 'published'
    assert adapter.container.call_args.args[2] is True


@pytest.mark.parametrize('value,expected', [
    ({'kind': 'event', 'category': 'outage', 'title': 'Seferihisar’da planlı elektrik kesintisi'}, True),
    ({'kind': 'announcement', 'category': 'outage', 'slides': [{}], 'title': 'Seferihisar’da su kesintisi'}, True),
    ({'kind': 'news', 'category': 'outage', 'slides': [{}], 'title': 'Seferihisar’da elektrik kesintisi'}, True),
    # A cut news report with a feed slot stays ordinary news (with its own photo).
    ({'kind': 'news', 'category': 'outage', 'slides': [{}], 'title': 'Seferihisar’da su kesintisi'}, False),
    ({'kind': 'news', 'category': 'outage', 'title': 'Seferihisar’da elektrik kesintisi'}, False),
    ({'kind': 'event', 'category': 'weather', 'title': 'Fırtına uyarısı'}, False),
    ({'kind': 'update', 'category': 'concert', 'slides': [{}], 'title': 'Konser güncellendi'}, False),
])
def test_only_cut_notices_are_switched_off(value, expected):
    assert outage_disabled(value) is expected


def test_the_check_log_and_panel_name_the_switch(store):
    result = {'status': 'empty', 'outage_story': OUTAGE_DISABLED, 'outage_facebook': OUTAGE_DISABLED}
    assert safe_result(result) == result
    validate_result(result)
    assert OUTAGE_DISABLED in STATUSES and OUTAGE_DISABLED not in FAILURES and not failed(result)
    assert summary(store, AT)['outage_stories_enabled'] is False


# --- Aynı haberin başka Seferihisar kaynağındaki gerçek fotoğrafı ---------------

def test_a_borrowed_photo_is_credited_to_its_publisher_in_the_caption(store, tmp_path, monkeypatch):
    own, other = road_story(store)
    photos, _ = manager(store, tmp_path, monkeypatch, {own['url']: page(own),
                                                       other['url']: page(other, f'<img src="{PHOTO}" alt="Açılış">')})
    post = {'id': 'a' * 24, 'kind': 'news', 'status': 'prepared', 'item_id': own['id'], 'revision': own['revision']}
    assert photos.for_post(post, {row['id']: row for row in store.items()})
    caption = 'Seferihisar çevreyolu açıldı.\n\nKaynak: Yerel gazete · https://paper.example/cevreyolu\n\n#seferihisar'
    assert 'Fotoğraf: Büyükşehir Belediyesi' in photo_credit_caption(caption, photos.credit(post))


SHORE = ('Gönüllüler sahilde plastik atık, cam şişe, sigara izmariti ve hayalet balıkçı ağı topladı; '
         'dalgıçlar deniz tabanından otomobil lastikleri çıkardı, toplanan atıklar geri dönüşüme gönderildi.')


def test_another_districts_report_never_lends_its_photo(store, tmp_path, monkeypatch):
    own = add(store, LOCAL, 'kiyi', 'Seferihisar’da kıyı temizliği: hayalet ağlar ve lastikler çıkarıldı',
              description='Seferihisar’da ' + SHORE, category='municipality')
    other = add(store, CITY, 'urla-kiyi', 'Urla’da kıyı temizliği: hayalet ağlar ve lastikler çıkarıldı',
                description='Urla’da ' + SHORE, category='municipality')
    # Without the district rule the two would count as one story.
    assert [row['id'] for row in reports(own, store.items())] == [other['id']]
    assert district_reason(other) == 'news_outside_district' and district_reason(own) is None
    photos, fetcher = manager(store, tmp_path, monkeypatch, {own['url']: page(own),
                                                             other['url']: page(other, f'<img src="{PHOTO}" alt="Kıyı">')})
    post = {'id': 'b' * 24, 'kind': 'news', 'status': 'prepared', 'item_id': own['id'], 'revision': own['revision']}
    assert photos.for_post(post, {row['id']: row for row in store.items()}) == {}
    assert other['url'] not in [call.args[0] for call in fetcher.get.call_args_list]
    assert not store.rows('SELECT id FROM source_photos')


def test_a_different_event_in_seferihisar_is_not_the_same_story(store, tmp_path, monkeypatch):
    own, _ = road_story(store)
    concert_news = add(store, CITY, 'konser', 'Başkan Tugay Seferihisar’da yaz konserini izledi',
                       description='Seferihisar Belediyesi’nin yaz konserinde sanatçılar sahne aldı, '
                                   'vatandaşlar Millet Bahçesi’nde buluştu.', category='concert')
    with store.db:  # Only the unrelated report remains as a candidate.
        store.db.execute('DELETE FROM items WHERE id NOT IN (?,?)', (own['id'], concert_news['id']))
    assert reports(own, store.items()) == []
    photos, fetcher = manager(store, tmp_path, monkeypatch, {own['url']: page(own),
                                                             concert_news['url']: page(concert_news, f'<img src="{PHOTO}">')})
    post = {'id': 'c' * 24, 'kind': 'news', 'status': 'prepared', 'item_id': own['id'], 'revision': own['revision']}
    assert photos.for_post(post, {row['id']: row for row in store.items()}) == {}
    fetcher.image.assert_not_called()


# --- Seferihisar Gündem: kimlik akıştan, boyut sınırı korunur ------------------

GUNDEM_URL = 'https://www.seferihisargundem.com/seferihisar-in-cinarlari-sahnede-yillara-meydan-okudu/3153/'
GUNDEM_TITLE = 'Seferihisar’ın çınarları sahnede yıllara meydan okudu'
GUNDEM_PLACEHOLDER = 'https://www.seferihisargundem.com/template/prime/assets/img/641x380.jpg?v=1'
GUNDEM_PHOTO = 'https://www.seferihisargundem.com/images/haberler/2026/12/seferihisar-in-cinarlari-sahnede-yillara-meydan-okudu-1659.jpg'


def gundem():
    return next(s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))
                if s['id'] == 'seferihisar-gundem')


def gundem_page():
    # The publisher's template, reduced: no article schema, a lazy photo whose
    # src is a 641x380 template placeholder (excluded only because the photo's
    # own link names the real file), an OpenGraph copy and a related story.
    return ('<html><head>'
            f'<link rel="canonical" href="{GUNDEM_URL}">'
            f'<meta property="og:image" content="{GUNDEM_PHOTO[:-4]}_1.jpg"></head><body>'
            f'<article><h1 class="post-title"> Seferihisar\'ın çınarları sahnede yıllara meydan okudu </h1>'
            f'<a data-fancybox="image" href="{GUNDEM_PHOTO}"><picture>'
            f'<img class="lazy" alt="{GUNDEM_TITLE}" data-src="{GUNDEM_PHOTO}" '
            f'src="{GUNDEM_PLACEHOLDER}"></picture></a>'
            '<div class="post-body"><div class="detay"><p>Yaş Alma Merkezi üyeleri yıl sonu gecesinde sahne aldı.</p></div></div>'
            '<a href="https://www.seferihisargundem.com/mandalina/3150/"><img alt="Mandalina" '
            'data-src="https://www.seferihisargundem.com/images/haberler/2026/12/mandalina-5388-t.jpg"></a>'
            '</article></body></html>')


def gundem_feed(title=GUNDEM_TITLE, stamp='Thu, 24 Dec 2026 06:58:32 GMT'):
    return (f'<rss><channel><item><title>{title}</title><link>{GUNDEM_URL}</link>'
            '<description>Seferihisar Belediyesi Seferiçınar Yaş Alma Merkezi’nin yıl sonu gecesi sahnede geçti.</description>'
            f'<pubDate>{stamp}</pubDate></item></channel></rss>')


def gundem_item():
    return {'kind': 'news', 'source_id': 'seferihisar-gundem', 'url': GUNDEM_URL, 'title': GUNDEM_TITLE,
            'published_at': '2026-12-24T09:58:32+03:00'}


def jpeg(size):
    raw = io.BytesIO()
    Image.new('RGB', size, '#456789').save(raw, 'JPEG')
    return raw.getvalue()


def test_gundem_article_identity_comes_from_its_feed():
    source = gundem()
    assert source['kind'] == 'rss' and source['photo_identity_reader'] == 'rss-html-v1'
    assert candidate_urls(gundem_page(), GUNDEM_URL, gundem_item(), source, feed_html=gundem_feed()) == [GUNDEM_PHOTO]
    with pytest.raises(ValueError, match='feed required'):
        candidate_urls(gundem_page(), GUNDEM_URL, gundem_item(), source)
    for changed in (gundem_feed(stamp='Thu, 24 Dec 2026 07:58:32 GMT'), gundem_feed(title='Seferihisar’da başka haber')):
        with pytest.raises(ValueError, match='identity'):
            candidate_urls(gundem_page(), GUNDEM_URL, gundem_item(), source, feed_html=changed)


def test_gundems_own_607_pixel_photo_passes_the_size_floor():
    # 28 Dec 2026, owner: every story's own picture is taken; the floor is 600 now.
    assert cleaned_photo(jpeg((607, 360)))
    with pytest.raises(ValueError, match='dimensions'):
        cleaned_photo(jpeg((590, 360)))
    assert cleaned_photo(jpeg((1600, 1070)))


# --- Aynı yazı bir turda iki kez okunduğunda tek revizyon --------------------

def test_an_article_read_from_its_feed_and_its_page_is_one_revision_a_run(tmp_path, at):
    url = 'https://www.egedesonsoz.com/seferihisarda-kiyi-temizligi'
    base = {'kind': 'news', 'category': 'municipality', 'source_id': 'egede-son-soz', 'source_name': "Ege'de Son Söz",
            'url': url, 'identity': url, 'sources': [url], 'title': 'Seferihisar’da kıyı temizliği yapıldı',
            'published_at': (at.replace(hour=9)).isoformat()}
    feed = {**base, 'description': 'Seferihisar’da gönüllüler sahilde atık topladı…'}
    detail = {**base, 'description': 'Seferihisar’da gönüllüler sahilde atık topladı; dalgıçlar deniz tabanını temizledi.'}
    fixture = tmp_path / 'items.json'
    fixture.write_text(json.dumps([feed, detail]), encoding='utf-8')
    for minutes in (0, 45):
        run(tmp_path / 'state.sqlite', tmp_path / 'public', Path('config/sources.json'),
            at.replace(minute=minutes), fixture)
    with closing(Store(tmp_path / 'state.sqlite')) as store:
        item = next(i for i in store.items() if i['url'] == url)
        assert item['revision'] == 1 and item['description'] == detail['description']
        assert not [p for p in store.posts() if p.get('item_id') == item['id'] and p['status'] == 'superseded']
