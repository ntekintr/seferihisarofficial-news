"""Owner, 14 Dec 2026: "Sadece Seferihisar" — Seferihisar content only.

The queue of that morning held an Urla roads story (12:30), Urla quiz-night
announcements and a weekly selection with an Urla concert. All passed the old
`domain.local` rule; the Urla items are held now. 23 Dec 2026: events at
Bademler Sanat Köyü stay published as the owner's single exception, so that
concert may join the selection. Seferihisar items, official weather/MGM, AFAD
and the power-cut rule are unchanged.
"""
from datetime import timedelta

import pytest

from seferihisar.district import evidence, post_reason, reason
from seferihisar.domain import local, parse_date
from seferihisar.operations import FAILURES, STATUSES
from seferihisar.schedule import prepare, prepare_digest, queue_item

AT = parse_date('2026-10-12T09:00:00+03:00')

# Shortened copies of the items queued on 14 Dec 2026.
URLA_ROADS = {'kind': 'news', 'category': 'transport', 'source_id': 'izmir-belediye',
              'source_name': 'İzmir Büyükşehir Belediyesi',
              'title': 'Urla’nın merkezindeki yollar yenileniyor',
              'description': 'İzmir Büyükşehir Belediyesi Urla’nın merkezinde yol yenileme çalışması başlattı.',
              'url': 'https://www.izmir.bel.tr/tr/Haberler/urla-yollar', 'sources': ['https://www.izmir.bel.tr/tr/Haberler/urla-yollar'],
              'published_at': '2026-10-12T08:00:00+03:00'}
QUIZ_NIGHT = {'kind': 'event', 'category': 'event', 'source_id': 'biletinial-sahne',
              'title': "Bir Garip Adam İle Quiz Night - Şarkı Sözlerini Tamamla (90'lar Türkçe Pop)",
              'description': 'Quiz gecesi.', 'location': 'Avlu Urla  İzmir İzmir'}
REBETIKO = {'kind': 'event', 'category': 'concert', 'source_id': 'bubilet-bademler',
            'title': "Rebetiko Kordelio 'Yunan Yemekleri & Gecesi'",
            'description': 'Yunan müzikleri ve yemekleri.', 'location': 'Bademler Sanat Köyü, Urla/İzmir'}


def test_the_queued_urla_examples_were_local_and_are_now_held():
    assert local(URLA_ROADS['title'] + ' ' + URLA_ROADS['description'] + ' yol çalış')
    assert reason(URLA_ROADS) == 'news_outside_district'
    assert reason(QUIZ_NIGHT) == 'event_outside_district'
    assert 'event_outside_district' in STATUSES and 'event_outside_district' not in FAILURES


# Owner, 23 Dec 2026 ("Hepsi için evet", task #77): Bademler Sanat Köyü is an exception.
@pytest.mark.parametrize('location', ['Bademler Sanat Köyü, Urla/İzmir',
                                      'Bademler Sanat Köyü Bademler Caddesi No:8 Bademler Mahallesi Urla İzmir İzmir',
                                      'BADEMLER SANAT KOYU'])
def test_bademler_sanat_koyu_events_stay_published(location):
    assert reason({**REBETIKO, 'location': location}) is None
    # The title naming Urla does not matter: the venue decides.
    assert reason({**REBETIKO, 'location': location, 'title': 'Urla’dan konuk sanatçıyla gece'}) is None


@pytest.mark.parametrize('item,code', [
    # Another venue in the Bademler neighbourhood is not the exempt venue.
    ({**REBETIKO, 'location': 'Bademler Mahallesi Köy Kahvesi, Urla/İzmir'}, 'event_outside_district'),
    ({**REBETIKO, 'source_id': 'biletinial-bademler', 'location': 'Avlu Urla, Urla/İzmir'}, 'event_outside_district'),
    # A venue named only in the blurb is not the event's location.
    ({**REBETIKO, 'location': '', 'description': 'Bademler Sanat Köyü ekibi Urla’da sahnede.'}, 'event_outside_district'),
    # News about Bademler or the venue is still held: the exception is for its events.
    ({'kind': 'news', 'category': 'culture', 'title': 'Bademler Sanat Köyü yeni sezonu açtı', 'description': 'Urla’daki köyde.'},
     'news_outside_district'),
    # The theatre rule (22 Nov 2026) still keeps other districts' plays out.
    ({**REBETIKO, 'category': 'theatre', 'title': 'Köy tiyatrosu oyunu', 'description': 'Tiyatro oyunu.'},
     'theatre_outside_district'),
])
def test_the_exception_is_only_the_venue_events(item, code):
    assert reason(item) == code


@pytest.mark.parametrize('item', [
    {'kind': 'news', 'category': 'news', 'title': 'Sığacık Limanı’nda temizlik', 'description': 'Gönüllüler çalıştı.'},
    {'kind': 'news', 'category': 'news', 'title': 'Ürkmez sahili için yeni düzenleme', 'description': ''},
    {'kind': 'news', 'category': 'news', 'title': 'Doğanbey kaplıcaları', 'description': 'Yenileme sürüyor.'},
    {'kind': 'news', 'category': 'news', 'title': 'Denizli’den Akarca’da müjde', 'description': 'Ruhsat çıktı.'},
    {'kind': 'news', 'category': 'news', 'title': 'Kazı sezonu tamamlandı', 'description': 'Teos Antik Kenti’nde bu yıl…'},
    # Seferihisar evidence keeps a story that also names a neighbour.
    {'kind': 'news', 'category': 'transport', 'title': 'Seferihisar–Urla seferleri artıyor', 'description': 'ESHOT duyurdu.'},
    {'kind': 'event', 'category': 'concert', 'title': 'Akustik gece', 'description': '', 'location': 'Teos Antik Tiyatrosu'},
    {'kind': 'event', 'category': 'festival', 'title': 'Mandalina Şenliği', 'description': 'Urla’dan da katılım bekleniyor.',
     'location': 'Seferihisar · Ulamış'},
    {'kind': 'event', 'category': 'family', 'title': 'Sığacık’ta çocuk atölyesi', 'description': '', 'location': ''},
])
def test_seferihisar_items_still_pass(item):
    assert reason(item) is None


@pytest.mark.parametrize('item,code', [
    ({'kind': 'news', 'category': 'news', 'title': 'Güzelbahçe Kent Konseyi toplandı', 'description': ''}, 'news_outside_district'),
    ({'kind': 'news', 'category': 'festival', 'title': 'Menderes’te Mandalina Festivali', 'description': 'Özdere sahnesi.'}, 'news_outside_district'),
    # A road named after Seferihisar is not Seferihisar.
    ({'kind': 'news', 'category': 'transport', 'title': 'Urla’da trafik düzenlemesi', 'description': 'Seferihisar yolu kapanacak.'},
     'news_outside_district'),
    ({'kind': 'event', 'category': 'concert', 'title': 'Blues Night', 'description': '', 'location': 'Avlu Urla Yeni, Zafer Cd. No:69, 35430 Urla/İzmir'},
     'event_outside_district'),
    # The venue decides even when the blurb names Seferihisar.
    ({'kind': 'event', 'category': 'concert', 'title': 'Seferihisarlı sanatçıdan konser', 'description': '', 'location': 'Güzelbahçe Kültür Merkezi'},
     'event_outside_district'),
    # No venue, and the text names Seferihisar beside another district: unclear, held.
    ({'kind': 'event', 'category': 'event', 'title': 'Urla ve Seferihisar bisiklet turu', 'description': '', 'location': ''},
     'event_outside_district'),
    ({'kind': 'event', 'category': 'event', 'title': 'Yılbaşı pazarı', 'description': 'İzmir’de.', 'location': 'İzmir'},
     'event_outside_district'),
])
def test_nearby_items_without_seferihisar_evidence_are_held(item, code):
    assert reason(item) == code


def test_service_rules_are_unchanged():
    weather = {'kind': 'news', 'category': 'weather', 'source_id': 'mgm', 'title': 'Meteorolojik Uyarı',
               'description': 'İzmir’in batı kıyıları (Karaburun, Çeşme, Urla) için kuvvetli rüzgâr uyarısı.'}
    valilik_weather = {**weather, 'source_id': 'izmir-valilik'}
    quake = {'kind': 'news', 'category': 'public', 'source_id': 'afad', 'title': 'AFAD kaydı: Ege Denizi',
             'description': 'Urla açıklarında 3.1 büyüklüğünde deprem.'}
    assert reason(weather) is None and reason(valilik_weather) is None and reason(quake) is None
    own_cut = {'kind': 'news', 'category': 'outage', 'title': 'Seferihisar’da elektrik kesintisi',
               'description': 'Bengiler mahallesinde kesinti yapılacak.'}
    urla_cut = {'kind': 'news', 'category': 'outage', 'title': 'Urla’da elektrik kesintisi',
                'description': 'Urla’da kesinti yapılacak.'}
    assert reason(own_cut) is None and reason(urla_cut) == 'outage_outside_district'


def test_evidence_ignores_streets_named_after_seferihisar():
    assert evidence('Sığacık') and evidence('Akarca’da') and evidence('Seferihisar · Ulamış')
    assert not evidence('Seferihisar Caddesi No:5, Urla') and not evidence('Urla-Seferihisar yolu')


def test_queued_urla_card_and_story_are_held_not_deleted(store):
    store.upsert(URLA_ROADS, AT.isoformat())
    item = store.items()[0]
    queue_item(store, item, 'news', AT, AT)
    prepare(store, AT + timedelta(minutes=5), refresh_digests=False)
    posts = store.posts()
    assert posts and {p['status'] for p in posts} == {'blocked_source'}
    assert {'reason': 'news_outside_district'} in store.rows('SELECT reason FROM withheld')


def event_item(event, title, location, start, url):
    return {**event, 'title': title, 'location': location, 'url': url, 'identity': url, 'sources': [url],
            'start': start.isoformat(), 'end': (start + timedelta(hours=2)).isoformat(), 'status': 'scheduled'}


def test_weekly_selection_keeps_seferihisar_and_bademler_sanat_koyu_events(store, event):
    start = AT + timedelta(days=2)
    own = event_item(event, 'Sığacık’ta akustik buluşma', 'Sığacık Kaleiçi', start, 'https://seferihisar.bel.tr/ornek/a')
    bademler = event_item(event, "Rebetiko Kordelio 'Yunan Yemekleri & Gecesi'", 'Bademler Sanat Köyü, Urla/İzmir',
                          start + timedelta(hours=3), 'https://seferihisar.bel.tr/ornek/b')
    urla = event_item(event, 'Blues Night', 'Avlu Urla Yeni, Zafer Cd. No:69, 35430 Urla/İzmir',
                      start + timedelta(hours=4), 'https://seferihisar.bel.tr/ornek/c')
    for value in (own, bademler, urla):
        store.upsert(value, AT.isoformat())
    prepare_digest(store, AT, 'weekly', 7)
    weekly = next(p for p in store.posts() if p['kind'] == 'weekly')
    assert weekly['title'] == 'Seferihisar’da Bu Hafta'
    assert weekly['source_urls'] == [own['url'], bademler['url']]
    assert 'Rebetiko' in weekly['caption'] and 'Blues Night' not in weekly['caption']
    assert 'Blues Night' not in str(weekly['slides'])
    items = {i['id']: i for i in store.items()}
    assert post_reason(weekly, items) is None


def test_a_queued_selection_naming_an_urla_event_is_held_until_rebuilt(store, event):
    start = AT + timedelta(days=2)
    own = event_item(event, 'Sığacık’ta akustik buluşma', 'Sığacık Kaleiçi', start, 'https://seferihisar.bel.tr/ornek/a')
    other = event_item(event, 'Blues Night', 'Avlu Urla, Urla/İzmir', start, 'https://seferihisar.bel.tr/ornek/b')
    ids = [store.upsert(v, AT.isoformat())[0] for v in (own, other)]
    items = {i['id']: i for i in store.items()}
    queued = {'id': 'f' * 24, 'kind': 'weekly', 'title': 'Seferihisar ve Çevresinde Bu Hafta', 'event_ids': ids,
              'formats': ['carousel', 'story']}
    assert post_reason(queued, items) == 'event_outside_district'
