"""Owner rule, 22 Nov 2026: power cuts and theatre only when in Seferihisar.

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
from seferihisar.instagram import publish_outage_story
from seferihisar.operations import failed, safe_result
from seferihisar.publication_policy import post_reason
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


@pytest.mark.parametrize('location', [
    # 1 Dec 2026: "Kaçış - La Fugue" went out as announcement, 3-day and same-day
    # reminder feeds from this Seferihisar venue; a local venue no longer helps.
    'Anart - Gösteri ve Sanat Evi · Turabiye Mah. 25.Sokak No2 / Seferihisar - İzmir',
    'Seferihisar Çağan Irmak Kültür Merkezi Hıdırlık Mahallesi 11 Eylül CAD. No:4/c Seferihisar İzmir',
    'Teos Antik Tiyatrosu',
    'Urla Hakan Çeken Kültür Merkezi · Yenikent, 75. Yıl Cumhuriyet Cd. 94 A, 35430 Urla/İzmir',
    'CSO ADA ANKARA Bankkart Mavi Salon Doğanbey Mahallesi, Talatpaşa Blv No:38, 06050 Altındağ/Ankara',
    '',
])
def test_theatre_is_never_published(location):
    assert district.reason(play(location)) == 'theatre_excluded'


@pytest.mark.parametrize('changes', [
    {'category': 'family', 'title': 'BÖCEK OTELİ', 'description': 'Çocuk Oyunu'},
    {'category': 'event', 'title': 'Bir Adamla İlişkiler', 'description': 'İnteraktif oyun gecesi.'},
    {'category': 'festival', 'url': 'https://example.org/etkinlik/1', 'ticket_url': None,
     'description': 'Gerçek çocuk tiyatrosu.'},
    {'category': 'event', 'url': 'https://example.org/etkinlik/2', 'ticket_url': None,
     'title': 'Çocuklar için müzikal', 'description': 'Aile gösterisi.'},
])
def test_stage_shows_of_other_categories_are_theatre_too(changes):
    assert district.reason(play('Seferihisar Çağan Irmak Kültür Merkezi', **changes)) == 'theatre_excluded'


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
    assert district.reason(item) is None


def test_other_nearby_content_keeps_the_existing_rule():
    concert = play('Urla Hakan Çeken Kültür Merkezi', url='https://example.org/konser',
                   category='concert', ticket_url=None, description='Açık hava konseri.')
    assert district.reason(concert) is None


def news(title, description='', category='news'):
    return {'kind': 'news', 'category': category, 'title': title, 'description': description,
            'url': 'https://www.instagram.com/p/EXAMPLE2/', 'published_at': AT.isoformat()}


@pytest.mark.parametrize('item', [
    news('Seferihisar Belediyesi vatandaş memnuniyet anketi başladı', 'Ankete katılmak için bağlantıya tıklayın.',
         'municipality'),
    news('Gençlik merkezi için görüşünüzü bekliyoruz', 'Kısa anketimizi doldurarak katkı sunabilirsiniz.'),
    news('Seferihisar’da kamuoyu araştırması sonuçları açıklandı'),
    news('Seferihisar sahnesinde yeni oyun', 'Belediye tiyatrosu ilk gösterisini yaptı.', 'theatre'),
])
def test_survey_and_theatre_news_are_not_published(item):
    assert district.reason(item) in ('survey_excluded', 'theatre_excluded')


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


def test_no_theatre_card_and_no_theatre_in_the_digest(store):
    for index, location in enumerate(('Urla Hakan Çeken Kültür Merkezi Urla/İzmir',
                                      'Seferihisar Çağan Irmak Kültür Merkezi Seferihisar İzmir')):
        url = f'https://biletinial.com/tr-tr/tiyatro/oyun-{index}'
        store.upsert(play(location, url=url, title=f'Oyun {index}'), AT.isoformat())
    concert = play('Urla Hakan Çeken Kültür Merkezi', url='https://example.org/konser', category='concert',
                   ticket_url=None, title='Urla konseri', description='Açık hava konseri.')
    store.upsert(concert, AT.isoformat())
    prepare(store, AT)
    weekly = next(p for p in store.posts() if p['kind'] == 'weekly')
    titles = [s['title'] for s in weekly['slides'][1:]]
    assert not any('Oyun' in t for t in titles)
    assert any('Urla konseri' in t for t in titles)
    assert post_reason(store, weekly, AT) is None
    plays = {i['id'] for i in store.items() if i['title'].startswith('Oyun')}
    assert not [p for p in store.posts() if p.get('item_id') in plays]


def test_a_theatre_card_queued_before_the_rule_is_held(store):
    key, _ = store.upsert(play('Seferihisar Çağan Irmak Kültür Merkezi Seferihisar İzmir'), AT.isoformat())
    item = next(i for i in store.items() if i['id'] == key)
    queue_item(store, item, 'announcement', AT, AT)  # as the old code queued it
    prepare(store, AT)
    held = next(p for p in store.posts() if p['item_id'] == key and not p.get('publish_format'))
    assert held['status'] == 'blocked_source'
    assert post_reason(store, held, AT) == 'theatre_excluded'


def test_hold_codes_are_recorded_as_holds_not_failures():
    for code in district.REASONS:
        value = safe_result({'status': code, 'outage_story': code})
        assert value == {'status': code, 'outage_story': code} and not failed(value)
