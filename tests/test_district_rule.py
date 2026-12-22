"""Owner rules: power cuts and theatre only when in Seferihisar (22 Nov 2026),
no surveys (1 Dec 2026), theatre as a story only (2 Dec 2026).

Evidence from the state of 22 Nov 2026: GDZ cuts of Urla, Güzelbahçe and
Özdere went out as stories (e.g. 21 Nov "Urla · Altıntaş, Yaka"), and plays at
Urla Hakan Çeken Kültür Merkezi and Bademler Sanat Köyü went out as feeds.
"""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from seferihisar import district
from seferihisar.domain import digest, parse_date
from seferihisar.editor import verify
from seferihisar.instagram import publish_one, publish_outage_story
from seferihisar.operations import failed, safe_result
from seferihisar.publication_policy import post_reason, story_only
from seferihisar.schedule import prepare, queue_item
from seferihisar.source_readers import gdz_planned_items
from tests.test_automatic_publication import api

SOURCES = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
AT = parse_date('2026-11-22T10:00:00+03:00')
SITE = 'https://example.org/'


def gdz(district_name, neighbourhoods):
    row = {'Kesinti_ID': '4000001', 'Durum': 'Planlandı', 'Sehir': 'İZMİR', 'Ilce': district_name,
           'Mahalle': neighbourhoods, 'MahalleSokak': [], 'Kesinti_Nedeni': 'Şebeke Bakım Çalışması',
           'Planlanan_Baslangic_Zamani': '2026-11-22T11:00:00'.replace('T', ' '),
           'Planlanan_Sona_Erme_Zamani': '2026-11-22 16:00:00'}
    body = json.dumps({'success': True, 'level': 'district_outages', 'city': 'İZMİR',
                       'district': district_name, 'data': [row], 'count': 1})
    return gdz_planned_items(body, SOURCES['gdz']['url'], SOURCES['gdz'], district_name, AT)


@pytest.mark.parametrize('name,neighbourhoods,expected', [
    ('SEFERİHİSAR', ['Beyler', 'Çolak İbrahim Bey', 'Turabiye'], None),
    ('SEFERİHİSAR', ['Payamlı'], None),
    ('URLA', ['Altıntaş', 'Yaka'], 'outage_outside_district'),
    ('GÜZELBAHÇE', ['Yalı'], 'outage_outside_district'),
    # A Seferihisar neighbourhood name does not make another district's cut local.
    ('GÜZELBAHÇE', ['Payamlı'], 'outage_outside_district'),
    ('MENDERES', ['Çukuraltı', 'Orta'], 'outage_outside_district'),
])
def test_gdz_cut_is_published_only_for_the_seferihisar_district(name, neighbourhoods, expected):
    [item] = gdz(name, neighbourhoods)
    assert district.reason(item) == expected
    assert verify(item, SOURCES['gdz'], AT) == expected


def play(location, url='https://biletinial.com/tr-tr/tiyatro/ornek-oyun', category='theatre', **extra):
    start = AT + timedelta(days=3)
    return {'kind': 'event', 'title': 'Örnek Oyun', 'description': 'Etkinlik duyurusu. Tek perdelik oyun.',
            'url': url, 'identity': url, 'sources': [url], 'source_id': 'biletinial', 'source_name': 'Biletinial',
            'category': category, 'start': start.isoformat(), 'end': (start + timedelta(hours=2)).isoformat(),
            'time_known': True, 'location': location, 'organizer': None, 'free': None, 'price': None,
            'currency': None, 'ticket_url': url, 'status': 'scheduled', 'previous_start': None, **extra}


@pytest.mark.parametrize('location,expected', [
    # 1 Dec 2026: "Kaçış - La Fugue" went out as announcement, 3-day and same-day
    # reminder feeds from this Seferihisar venue; from 2 Dec it is a story only.
    ('Anart - Gösteri ve Sanat Evi · Turabiye Mah. 25.Sokak No2 / Seferihisar - İzmir', None),
    ('Seferihisar Çağan Irmak Kültür Merkezi Hıdırlık Mahallesi 11 Eylül CAD. No:4/c Seferihisar İzmir', None),
    ('Teos Antik Tiyatrosu', None),
    ('Urla Hakan Çeken Kültür Merkezi · Yenikent, 75. Yıl Cumhuriyet Cd. 94 A, 35430 Urla/İzmir',
     'theatre_outside_district'),
    # A Seferihisar neighbourhood name in another province's address is not Seferihisar.
    ('CSO ADA ANKARA Bankkart Mavi Salon Doğanbey Mahallesi, Talatpaşa Blv No:38, 06050 Altındağ/Ankara',
     'theatre_outside_district'),
    ('', 'theatre_location_unconfirmed'),
])
def test_theatre_is_published_only_in_seferihisar_and_never_in_the_feed(location, expected):
    item = play(location)
    assert district.reason(item) == expected
    assert district.feed_reason(item) == (expected or 'theatre_story_only')


def test_the_play_blurb_does_not_decide_the_district():
    item = play('Urla Hakan Çeken Kültür Merkezi Urla/İzmir', description='Seferihisar’lı yazarın oyunu.')
    assert district.reason(item) == 'theatre_outside_district'


@pytest.mark.parametrize('changes', [
    {'category': 'family', 'title': 'BÖCEK OTELİ', 'description': 'Çocuk Oyunu'},
    {'category': 'event', 'title': 'Bir Adamla İlişkiler', 'description': 'İnteraktif oyun gecesi.'},
    {'category': 'festival', 'url': 'https://example.org/etkinlik/1', 'ticket_url': None,
     'description': 'Gerçek çocuk tiyatrosu.'},
    {'category': 'event', 'url': 'https://example.org/etkinlik/2', 'ticket_url': None,
     'title': 'Çocuklar için müzikal', 'description': 'Aile gösterisi.'},
])
def test_stage_shows_of_other_categories_are_theatre_too(changes):
    item = play('Seferihisar Çağan Irmak Kültür Merkezi', **changes)
    assert district.reason(item) is None and district.feed_reason(item) == 'theatre_story_only'


@pytest.mark.parametrize('changes', [
    {'category': 'concert', 'title': 'Teos’ta yaz konseri',
     'description': 'Teos Antik Tiyatrosu’nda açık hava konseri.'},
    {'category': 'festival', 'title': 'Ürkmez Kültür ve Sanat Festivali',
     'description': 'Ürkmez Tiyatro Salonu’nda üç gün sürecek festival.'},
    # The category came from the venue's name alone.
    {'category': 'theatre', 'title': 'Teos Antik Tiyatrosu’nda rehberli gezi',
     'description': 'Ören yerinde ücretsiz tur.'},
])
def test_a_venue_called_a_theatre_is_not_a_play(changes):
    item = play('Teos Antik Kenti Seferihisar', url='https://example.org/etkinlik/3', ticket_url=None, **changes)
    assert district.feed_reason(item) is None


def test_other_nearby_content_is_held_since_seferihisar_only():
    # 14 Dec 2026, "Sadece Seferihisar": a nearby concert no longer keeps domain.local.
    concert = play('Urla Hakan Çeken Kültür Merkezi', url='https://example.org/konser',
                   category='concert', ticket_url=None, description='Açık hava konseri.')
    assert district.reason(concert) == 'event_outside_district'
    assert district.reason({**concert, 'location': 'Sığacık Kaleiçi Seferihisar'}) is None


def news(title, description='', category='news'):
    return {'kind': 'news', 'category': category, 'title': title, 'description': description,
            'url': 'https://www.instagram.com/p/EXAMPLE2/', 'published_at': AT.isoformat()}


@pytest.mark.parametrize('item', [
    news('Seferihisar Belediyesi vatandaş memnuniyet anketi başladı', 'Ankete katılmak için bağlantıya tıklayın.',
         'municipality'),
    news('Gençlik merkezi için görüşünüzü bekliyoruz', 'Kısa anketimizi doldurarak katkı sunabilirsiniz.'),
    news('Seferihisar’da kamuoyu araştırması sonuçları açıklandı'),
])
def test_survey_news_is_not_published(item):
    assert district.reason(item) == 'survey_excluded'


def test_seferihisar_theatre_news_is_a_story_only():
    item = news('Seferihisar sahnesinde yeni oyun', 'Belediye tiyatrosu ilk gösterisini yaptı.', 'theatre')
    assert district.reason(item) is None and district.feed_reason(item) == 'theatre_story_only'
    assert district.reason(news('Urla’da yeni oyun', 'Belediye tiyatrosu sahnede.', 'theatre')) == 'theatre_outside_district'


def test_other_local_news_is_not_touched():
    assert district.reason(news('Sığacık Kalesi’nde restorasyon sürüyor', 'Çalışmalar yıl sonunda bitecek.')) is None


def notice(description, title='Planlı elektrik kesintisi duyurusu'):
    return {'kind': 'news', 'category': 'outage', 'title': title, 'description': description,
            'url': 'https://www.instagram.com/p/EXAMPLE1/', 'published_at': AT.isoformat()}


def test_multi_district_notice_keeps_only_the_seferihisar_lines():
    item = district.scope(notice('Yarın 09:00-17:00 arası planlı kesinti yapılacak.\n'
                                 'Seferihisar: Sığacık, Akarca\nUrla: Altıntaş, Yaka\nGüzelbahçe: Yalı'))
    assert item['description'] == 'Yarın 09:00-17:00 arası planlı kesinti yapılacak.\nSeferihisar: Sığacık, Akarca'
    assert district.reason(item) is None


@pytest.mark.parametrize('description,title,expected', [
    ('Urla: Altıntaş\nGüzelbahçe: Yalı', 'Planlı elektrik kesintisi duyurusu', 'outage_outside_district'),
    ('Seferihisar, Urla ve Güzelbahçe’de elektrik kesintisi olacak.', 'Planlı elektrik kesintisi duyurusu', 'outage_mixed_districts'),
    ('Seferihisar: Sığacık', 'Urla ve Seferihisar’da elektrik kesintisi', 'outage_mixed_districts'),
    ('Kesinti duyurusu.', 'İzmir’de elektrik kesintisi', 'outage_outside_district'),
])
def test_notice_that_cannot_be_split_or_has_no_seferihisar_line_is_withheld(description, title, expected):
    assert district.reason(district.scope(notice(description, title))) == expected


def test_non_notice_news_in_outage_category_is_not_touched():
    item = {'kind': 'news', 'category': 'outage', 'title': 'Seferihisar ve Urla’ya elektrikli otobüs',
            'description': 'Yeni hat açıldı.'}
    assert district.reason(item) is None and district.scope(item) is item


def outage_event(store, place, neighbourhoods):
    [item] = gdz({'Seferihisar': 'SEFERİHİSAR', 'Urla': 'URLA'}[place], neighbourhoods)
    item['identity'] = item['url'] + '#' + place
    key, _ = store.upsert(item, AT.isoformat())
    return next(i for i in store.items() if i['id'] == key)


def test_queued_cards_of_other_districts_are_held_with_a_reason(store):
    """Cards queued before this rule are re-evaluated on every run, state untouched by hand."""
    urla = outage_event(store, 'Urla', ['Altıntaş', 'Yaka'])
    local = outage_event(store, 'Seferihisar', ['Sığacık'])
    queue_item(store, urla, 'announcement', AT, AT)  # as the old code queued it
    prepare(store, AT)
    status = {p['item_id']: p['status'] for p in store.posts() if not p.get('publish_format')}
    assert status == {urla['id']: 'blocked_source', local['id']: 'prepared'}
    held = next(p for p in store.posts() if p['item_id'] == urla['id'])
    reason = store.rows('SELECT reason FROM withheld WHERE id=?', (digest(held['id']),))
    assert reason and reason[0]['reason'] == 'outage_outside_district'
    assert post_reason(store, held, AT) == 'outage_outside_district'
    # A later run does not release it.
    prepare(store, AT + timedelta(minutes=5))
    assert next(p for p in store.posts() if p['id'] == held['id'])['status'] == 'blocked_source'


def test_only_the_seferihisar_cut_reaches_the_story(store):
    urla = outage_event(store, 'Urla', ['Altıntaş'])
    queue_item(store, urla, 'announcement', AT, AT)
    outage_event(store, 'Seferihisar', ['Sığacık'])
    prepare(store, AT)
    assets = {p['id']: {'feed': [f"media/{p['id']}/feed-1.jpg"], 'story': [f"media/{p['id']}/story-1.jpg"]}
              for p in store.posts() if not p.get('publish_format')}
    adapter = api()
    assert publish_outage_story(store, AT, SITE, assets, adapter)['status'] == 'published'
    later = AT + timedelta(minutes=46)
    with store.db:
        store.db.execute('UPDATE items SET last_seen=?', (later.isoformat(),))
    assert publish_outage_story(store, later, SITE, assets, adapter)['status'] == 'empty'
    published = [p['title'] for p in store.posts() if p['status'] == 'published']
    assert published == ['Seferihisar’da planlı elektrik kesintisi · Story 1']


def theatre_and_concert(store):
    plays = {}
    for index, location in enumerate(('Urla Hakan Çeken Kültür Merkezi Urla/İzmir',
                                      'Seferihisar Çağan Irmak Kültür Merkezi Seferihisar İzmir')):
        url = f'https://biletinial.com/tr-tr/tiyatro/oyun-{index}'
        plays[index], _ = store.upsert(play(location, url=url, title=f'Oyun {index}'), AT.isoformat())
    # 14 Dec 2026: only a Seferihisar concert can join the selection.
    concert = play('Sığacık Kaleiçi Seferihisar', url='https://example.org/konser', category='concert',
                   ticket_url=None, title='Sığacık konseri', description='Açık hava konseri.')
    store.upsert(concert, AT.isoformat())
    return plays


def test_seferihisar_theatre_is_queued_as_a_story_only_and_left_out_of_the_digest(store):
    urla, local = theatre_and_concert(store).values()
    prepare(store, AT)
    weekly = next(p for p in store.posts() if p['kind'] == 'weekly')
    titles = [s['title'] for s in weekly['slides'][1:]]
    assert not any('Oyun' in t for t in titles)
    assert any('Sığacık konseri' in t for t in titles)
    assert post_reason(store, weekly, AT) is None
    assert not [p for p in store.posts() if p.get('item_id') == urla]
    cards = [p for p in store.posts() if p.get('item_id') == local]
    assert cards and all(p['formats'] == ['story'] and story_only(p) for p in cards)
    concert = next(p for p in store.posts() if p['title'].startswith('Sığacık konseri') or 'Sığacık konseri' in p['title'])
    assert not story_only(concert)


def assets_for(store):
    return {p['id']: {'feed': [f"media/{p['id']}/feed-1.jpg"], 'story': [f"media/{p['id']}/story-1.jpg"]}
            for p in store.posts() if not p.get('publish_format')}


def test_the_theatre_card_goes_out_as_a_story_and_never_as_a_feed(store):
    theatre_and_concert(store)
    prepare(store, AT)
    local = next(i for i in store.items() if i['title'] == 'Oyun 1')
    due = AT.replace(hour=15)
    with store.db:
        store.db.execute('UPDATE items SET last_seen=?', (due.isoformat(),))
    adapter = api()
    for minutes in (0, 46, 92):  # every feed the queue offers
        publish_one(store, due + timedelta(minutes=minutes), SITE, assets_for(store), adapter=adapter)
    feeds = [p for p in store.posts() if p['status'] == 'published' and not p.get('publish_format')]
    assert feeds and all(p.get('item_id') != local['id'] for p in feeds)
    due += timedelta(minutes=140)
    with store.db:
        store.db.execute('UPDATE items SET last_seen=?', (due.isoformat(),))
    result = publish_outage_story(store, due, SITE, assets_for(store), adapter)
    assert result['status'] == 'published'
    story = next(p for p in store.posts() if p['status'] == 'published' and p.get('publish_format') == 'story'
                 and p['item_id'] == local['id'])
    parent = next(p for p in store.posts() if p['id'] == story['parent_post_id'])
    assert parent['status'] == 'prepared'  # no feed post ever goes first
    # The announcement and the 3-day reminder are both due; one story a day.
    later = due + timedelta(minutes=46)
    with store.db:
        store.db.execute('UPDATE items SET last_seen=?', (later.isoformat(),))
    assert publish_outage_story(store, later, SITE, assets_for(store), adapter)['status'] == 'empty'
    stories = [p for p in store.posts() if p['status'] == 'published' and p.get('item_id') == local['id']]
    assert len(stories) == 1


def test_the_theatre_announcement_story_waits_for_its_slot(store):
    start = AT + timedelta(days=10)
    store.upsert(play('Seferihisar Çağan Irmak Kültür Merkezi Seferihisar İzmir', start=start.isoformat(),
                      end=(start + timedelta(hours=2)).isoformat()), AT.isoformat())
    prepare(store, AT)  # 10:00; an announcement is due at 15:00
    adapter = api()
    assert publish_outage_story(store, AT, SITE, assets_for(store), adapter)['status'] == 'empty'
    due = AT.replace(hour=15)
    with store.db:
        store.db.execute('UPDATE items SET last_seen=?', (due.isoformat(),))
    assert publish_outage_story(store, due, SITE, assets_for(store), adapter)['status'] == 'published'


def test_a_theatre_feed_card_queued_before_the_rule_becomes_a_story_only(store):
    key, _ = store.upsert(play('Seferihisar Çağan Irmak Kültür Merkezi Seferihisar İzmir'), AT.isoformat())
    item = next(i for i in store.items() if i['id'] == key)
    queue_item(store, item, 'announcement', AT, AT)
    old = next(p for p in store.posts() if p['item_id'] == key)
    old['formats'] = ['carousel', 'story']  # as the code before 2 Dec queued it
    with store.db:
        store.db.execute('UPDATE posts SET payload=? WHERE id=?', (json.dumps(old, ensure_ascii=False), old['id']))
    assert district.post_reason(old, {key: item}) == 'theatre_story_only'
    prepare(store, AT)
    prepare(store, AT + timedelta(minutes=1))
    card = next(p for p in store.posts() if p['id'] == old['id'])
    assert card['formats'] == ['story'] and card['status'] == 'prepared'
    assert post_reason(store, card, AT) is None


def test_another_districts_theatre_card_queued_before_is_held(store):
    key, _ = store.upsert(play('Urla Hakan Çeken Kültür Merkezi Urla/İzmir'), AT.isoformat())
    item = next(i for i in store.items() if i['id'] == key)
    queue_item(store, item, 'announcement', AT, AT)
    prepare(store, AT)
    held = next(p for p in store.posts() if p['item_id'] == key and not p.get('publish_format'))
    assert held['status'] == 'blocked_source'
    assert post_reason(store, held, AT) == 'theatre_outside_district'


def test_hold_codes_are_recorded_as_holds_not_failures():
    for code in district.REASONS:
        value = safe_result({'status': code, 'outage_story': code})
        assert value == {'status': code, 'outage_story': code} and not failed(value)
