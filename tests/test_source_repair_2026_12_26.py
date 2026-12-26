"""26 Dec 2026 source review, owner: "Evet kesin kalıcı kaynak hazırla".

- The municipality's news page was read but every story had no text: the reader
  took the heading box for the article. No story was ever stored from it.
- İlçe MEM's feed carries titles only; the text is on the article page.
- İzmir Art was rebuilt; its old event data answers 410.
- "bölüm" (section) was held as "ölüm" (death).
- Two local papers are added, eight out-of-district readers retired.
"""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from seferihisar.collect import Fetcher, collect_source, izmir_art_items, structured
from seferihisar.domain import now, parse_date
from seferihisar.editor import verify
from seferihisar.instagram_source_photos import build
from seferihisar.instagram_sources import instagram_sources, username
from seferihisar.source_photo_data import approved_image_url, delivery_sources, same_event_artwork
from seferihisar.source_photos import SourcePhotos, candidate_urls, photo_credits
from seferihisar.store import Store

SOURCES = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
CATALOG = {e.get('reader_id', e['id']): e for e in json.loads(Path('config/source_catalog.json').read_text(encoding='utf-8'))}
AT = parse_date('2026-12-26T12:00:00+03:00')


class Pages:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url):
        self.calls.append(url)
        return self.pages[url], url


# --- Seferihisar Belediyesi -------------------------------------------------

STORY = 'https://seferihisar.bel.tr/seferihisarda-yeni-yil-oncesi-zabita-denetimleri'
PICTURE = '/assets/img/sayfalar/buyuk/zabita-denetimleri.webp'
TITLE = 'Seferihisar’da yeni yıl öncesi zabıta denetimleri sıklaştırıldı'
FIRST = 'Seferihisar Belediyesi, yeni yıl öncesinde ilçe genelinde denetimlerini artırdı.'
GALLERY = 'Bu uzun satır fotoğraf galerisinin altında duran başka bir yazıdır.'


def municipal(title=TITLE):
    # The template's own defects (trailing commas) are kept.
    ld = ('{"@context": "https://schema.org", "@type": "Article", "headline": "' + title + '", "image": ["x"],'
          ' "publisher": {"@type": "Organization", "name": "Seferihisar Belediyesi",},'
          ' "datePublished": "2026-12-24",}')
    return f'''<html><head><meta property="og:image" content="https://seferihisar.bel.tr{PICTURE}">
<script type="application/ld+json">{ld}</script></head><body><div class="col-md-9">
<div class="inner pd0"><div class="right-title">{title}</div></div>
<div class="inner"><a href="{PICTURE}"><img id="MainContent_img" src="{PICTURE}"></a><p>{FIRST}</p></div>
<div id="MainContent_pnlFoto"><div class="inner single"><p>{GALLERY}</p></div></div>
<div class="inner single"><p>{GALLERY}</p></div></div></body></html>'''


def test_the_municipal_story_has_its_text_and_is_accepted():
    source = SOURCES['seferihisar-belediye']
    item, = structured(municipal(), STORY, source)
    assert item['description'] == FIRST
    assert verify(item, source, AT) is None


def test_the_municipal_story_shows_its_own_photograph():
    source = SOURCES['seferihisar-belediye']
    item, = structured(municipal(), STORY, source)
    assert candidate_urls(municipal(), STORY, item, source) == ['https://seferihisar.bel.tr' + PICTURE]


def test_municipal_announcements_use_the_same_body():
    assert SOURCES['seferihisar-duyurular']['article_selector'] == SOURCES['seferihisar-belediye']['article_selector']


# --- İlçe Millî Eğitim ------------------------------------------------------

MEM = 'https://seferihisar.meb.gov.tr/www/dernek-ziyareti/icerik/1743'


def mem_page(published='Yayın : 25.12.2026 17:11'):
    return f'''<html><body><h2 class="main-title">Dernekten Müdürlüğümüze Ziyaret</h2>
<div class="content article-detay"><div class="content-image"><div class="date">
<div class="info-item"><i class="bi bi-eye"></i> <span>18</span></div>
<div class="info-item"><i class="bi bi-clock watch"></i> <span> Güncelleme : 26.12.2026 09:23 </span></div>
<div class="info-item"><i class="bi bi-calendar2 pe-1"></i> <span> {published} </span></div></div></div>
<p>Seferihisar’daki okullarda yürütülecek iş birliği çalışmaları görüşüldü.</p></div></body></html>'''


def mem_feed(link=MEM):
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>t</title><item>'
            f'<title>Dernekten Müdürlüğümüze Ziyaret</title><link>{link}</link>'
            '<pubDate>Fri, 25 Dec 2026 17:23:39 +0300</pubDate><description></description></item></channel></rss>')


def test_mem_story_is_read_from_its_page_even_when_the_title_names_no_place():
    source = SOURCES['seferihisar-mem']
    items, _, errors = collect_source(source, Pages({source['url']: mem_feed(), MEM: mem_page()}), [])
    assert not errors
    item, = items
    assert item['published_at'] == '2026-12-25T17:11:00+03:00'  # publication, not the update time
    assert item['description'].startswith('Seferihisar’daki okullarda')
    assert verify(item, source, AT) is None


@pytest.mark.parametrize('published', ['', '25.12.2026 17:11', 'Güncelleme : 25.12.2026 17:11', 'Yayın : 25.12.2026'])
def test_mem_story_without_its_labelled_publication_time_is_not_dated(published):
    assert structured(mem_page(published), MEM, SOURCES['seferihisar-mem']) == []


def test_mem_feed_never_leads_to_another_host():
    source = SOURCES['seferihisar-mem']
    pages = Pages({source['url']: mem_feed('https://example.org/www/x/icerik/1')})
    assert collect_source(source, pages, []) == ([], [], []) and pages.calls == [source['url']]


# --- İzmir Art --------------------------------------------------------------

ART = SOURCES['izmir-art']
EVENT = 'https://www.izmir.art/etkinlikler/kukla-bulusmasi'
UPLOAD = 'izmir.art/uploads/f1a9e8e9-7672-410b-9a83-9bf935738161.png'
SEFERIHISAR = 'Turabiye Mah. 25. Sokak No:2 Seferihisar/İzmir'


def stamp(days, hour=16):
    day = (now() + timedelta(days=days)).date()
    return f'{day}T{hour:02d}:00:00.000Z'


def session(sid='22346', days=3, venue='Anart', address=None, hour=16):
    return {'id': sid, 'name': None, 'startDate': stamp(days, hour), 'endDate': stamp(days, hour + 1),
            'venue': venue, 'address': address}


def event_page(sessions=None, title='Kukla Buluşması', og=f'https://izmir.art/paylasim-gorseli/{UPLOAD}', **changes):
    detail = {'content': '<p>Kukla \\ "gösterisi"</p>', 'description': None, 'categoryName': 'Atölye', 'biletler': [],
              'isPaid': False, 'isFree': True, 'organizasyon': 'Anart', 'address': SEFERIHISAR, 'venue': 'Anart', **changes}
    stream = ('6c:["$","$L6f",null,' + json.dumps(detail, ensure_ascii=False) + ']\n'
              '34:["$","$L34",null,' + json.dumps({'seanslar': [session()] if sessions is None else sessions}, ensure_ascii=False) + ']\n')
    # The site cuts its data at arbitrary points.
    half = len(stream) // 2
    scripts = ''.join(f'<script>self.__next_f.push([1,{json.dumps(part, ensure_ascii=False)}])</script>'
                      for part in (stream[:half], stream[half:]))
    return f'<html><head><meta property="og:image" content="{og}"></head><body><h1>{title}</h1>{scripts}</body></html>'


def art_items(**kwargs):
    return izmir_art_items(event_page(**kwargs), EVENT, ART)


def test_a_session_keeps_its_date_time_zone_venue_and_identity():
    item, = art_items()
    day = (now() + timedelta(days=3)).date()
    assert item['start'] == f'{day}T19:00:00+03:00' and item['end'] == f'{day}T20:00:00+03:00' and item['time_known']
    assert item['location'] == 'Anart · ' + SEFERIHISAR and item['organizer'] == 'Anart'
    assert item['url'] == item['identity'] == EVENT + '?seans=22346' and item['free'] is True
    assert verify(item, ART, now()) is None


def test_only_the_approved_bademler_venue_passes_outside_the_district():
    address = 'Bademler, Bademler Cd. No:8, 35432 Urla/İzmir'
    item, = art_items(sessions=[session(venue='Bademler Sanat Köyü')], venue='Bademler Sanat Köyü', address=address)
    assert verify(item, ART, now()) is None
    item, = art_items(sessions=[session(venue='UrlaDam')], venue='UrlaDam', address='Camiatik Mah. Urla/İzmir')
    assert verify(item, ART, now()) == 'event_outside_district'


def test_a_touring_session_does_not_borrow_the_pages_address():
    assert art_items(sessions=[session(venue='Başka Sahne')]) == []
    assert art_items(sessions=[session(venue='Başka Sahne', address='Konak/İzmir')]) == []


def test_past_broken_and_undated_sessions_are_left_out():
    broken = [session(days=-3), session(sid='x'), {**session(), 'startDate': None},
              {**session(), 'endDate': stamp(1)}, 'metin']
    assert art_items(sessions=broken) == []


def test_midnight_is_an_unknown_time_and_prices_are_not_guessed():
    item, = art_items(sessions=[session(hour=21)])
    assert not item['time_known']
    item, = art_items(isPaid=True, isFree=False, biletler=[{'price': 250, 'currency': 'TRY'}])
    assert (item['free'], item['price'], item['currency']) == (False, '250', 'TRY')
    item, = art_items(isPaid=True, isFree=False, biletler=[{'price': 250, 'currency': 'TRY'}, {'price': 400, 'currency': 'TRY'}])
    assert (item['free'], item['price']) == (False, None)


def test_cancellation_must_be_said_of_the_event_not_in_the_house_rules():
    assert art_items(description='Etkinlik iptal edilmiştir.')[0]['status'] == 'cancelled'
    assert art_items(kurallar='İptal edilmesi durumunda bilet iadesi yapılır.')[0]['status'] == 'scheduled'


@pytest.mark.parametrize('html', ['<html><body><h1>Kukla</h1></body></html>', event_page(title='')])
def test_a_changed_template_is_a_failure_not_an_empty_calendar(html):
    with pytest.raises(ValueError):
        izmir_art_items(html, EVENT, ART)


@pytest.mark.parametrize('title,kept', [('Çocuk Çini Atölyesi', 0), ('ÇİNİ ATÖLYESİ', 0), ('Çinili Köşk Gezisi', 1)])
def test_the_tile_workshops_the_owner_declined_do_not_come_back(title, kept):
    assert len(art_items(title=title)) == kept


def test_both_district_lists_are_read_and_links_stay_on_the_event_pages():
    seferihisar, urla = ART['listing_urls']
    anchors = ('<a href="/etkinlikler/kukla-bulusmasi"></a><a href="/etkinlikler?page=2"></a>'
               '<a href="https://example.org/etkinlikler/x"></a><a href="/etkinlikler/a/b"></a>')
    pages = Pages({seferihisar: anchors, urla: anchors, EVENT: event_page()})
    items, _, errors = collect_source(ART, pages, [])
    assert not errors and len(items) == 1 and pages.calls == [seferihisar, urla, EVENT]


def test_the_poster_behind_the_share_picture_is_the_events_image():
    item, = art_items()
    assert candidate_urls(event_page(), item['url'], item, ART) == ['https://' + UPLOAD]
    old = 'www.izmir.art/imgServ/img/uploads/image-' + 'a' * 40 + '.png'
    assert candidate_urls(event_page(og='https://izmir.art/paylasim-gorseli/' + old), item['url'], item, ART) == ['https://' + old]


def test_only_the_upload_folder_of_the_bare_domain_is_opened():
    assert approved_image_url('izmir-art', EVENT, 'https://' + UPLOAD)
    for other in ('https://izmir.art/logo.png', 'https://example.org/uploads/f1a9e8e9-7672-410b-9a83-9bf935738161.png'):
        assert not approved_image_url('izmir-art', EVENT, other)
    cdn, = [row for row in delivery_sources({'izmir-art': ART})]
    assert cdn['url'] == 'https://izmir.art/' and cdn['allow_missing_robots'] is False


def test_sessions_of_one_new_style_show_share_its_poster():
    first, second = art_items(sessions=[session('1'), session('2', days=4)])
    evidence = {'version': 'source-photo-event-v1', 'source_id': 'izmir-art', 'source_url': first['url'],
                'title': first['title'], 'subject': 'workshop'}
    from seferihisar.source_photo_data import photo_subject_for_reuse
    evidence['subject'] = photo_subject_for_reuse(first)
    assert same_event_artwork(evidence, second)


# --- "bölüm" is not "ölüm" --------------------------------------------------

def news(description, title='Seferihisar’da yeni yatırım'):
    return {'kind': 'news', 'title': title, 'description': description, 'url': STORY, 'identity': STORY,
            'source_id': 'seferihisar-belediye', 'source_name': 'Seferihisar Belediyesi', 'category': 'news',
            'published_at': '2026-12-24T12:00:00+03:00', 'sources': [STORY]}


@pytest.mark.parametrize('text', ['Derenin 1,6 kilometrelik bölümü genişletilerek taşıma kapasitesi artırılacak.',
                                  'Barınakta 24 yeni barınma BÖLÜMÜ hizmete açıldı ve bakım başladı.',
                                  'Zeytin ağaçlarıyla ölümsüzleştirilen hatıra gelecek nesillere uzanacak.'])
def test_a_section_or_an_immortal_memory_is_not_a_death(text):
    assert verify(news(text), SOURCES['seferihisar-belediye'], AT) is None


@pytest.mark.parametrize('text', ['Kazada ölüm haberi geldi ve inceleme başlatıldı.', 'Ölümlü kaza sonrası yol trafiğe kapatıldı.',
                                  'Yolun bir bölümünde meydana gelen kazada ölümler yaşandı.', 'Kazada bir kişi öldü, yol kapandı.'])
def test_a_death_still_waits_for_a_human(text):
    assert verify(news(text), SOURCES['seferihisar-belediye'], AT) == 'human_review_required'


# --- New and retired sources ------------------------------------------------

NEW = ('olusum-haber', 'gazete-yenigun', 'instagram-olusum-haber')
RETIRED = ('urla-belediye', 'urla-kaymakamlik', 'urla-ada-haber', 'urla-ot', 'barbaros-oyuk',
           'guzelbahce-belediye', 'menderes-belediye', 'menderes-kaymakamlik')


def test_new_local_papers_are_connected():
    for sid in NEW:
        assert SOURCES[sid]['enabled'] and SOURCES[sid]['trusted'] and CATALOG[sid]['status'] == 'connected'
    assert username(SOURCES['instagram-olusum-haber']) == 'olusumhaber'
    assert SOURCES['instagram-olusum-haber'] in instagram_sources(SOURCES.values())
    assert len(instagram_sources(SOURCES.values())) <= 20


def test_a_new_papers_columns_videos_and_other_districts_are_not_followed():
    source = SOURCES['olusum-haber']
    links = ['/seferihisarda-yeni-yil/39738', '/video/seferihisar-gundem/38431', '/yazarlar/x/seferihisar-kose/39123',
             '/menderes-konseri/39801']
    names = ('Seferihisar’da yeni yıl', 'Seferihisar gündemi', 'Seferihisar köşesi', 'Menderes’te konser')
    listing = ''.join(f'<a href="https://www.olusumhaber.com{link}">{name}</a>' for link, name in zip(links, names))
    pages = Pages({**{url: listing for url in source['listing_urls']},
                   'https://www.olusumhaber.com' + links[0]: '<html></html>'})
    collect_source(source, pages, [])
    assert pages.calls == source['listing_urls'] + ['https://www.olusumhaber.com' + links[0]]


def test_no_own_photograph_of_a_source_without_a_recorded_permission(tmp_path, monkeypatch):
    assert not set(NEW) & set(photo_credits())
    store = Store(tmp_path / 'state.sqlite')
    try:
        assert not set(NEW) & set(SourcePhotos(store, AT, tmp_path / 'p', list(SOURCES.values())).sources)
    finally:
        store.close()
    url = 'https://www.instagram.com/p/ABCDE12345/'
    item = {**news('Seferihisar’da öğrenciler zeytin hasadı yaptı.'), 'source_id': 'instagram-olusum-haber', 'url': url}
    monkeypatch.setattr('seferihisar.instagram_source_photos.consume', lambda *args: ([item], []))
    monkeypatch.setattr('seferihisar.instagram_source_photos.publication_reason', lambda *args: None)
    path = tmp_path / 'public.json'
    path.write_text(json.dumps({'generated_at': AT.isoformat()}), encoding='utf-8')
    data, blobs = build(path, list(SOURCES.values()), AT, graph=object(), images=object())
    assert data['photos'] == data['checks'] == [] and blobs == {}


@pytest.mark.parametrize('sid', RETIRED)
def test_out_of_district_readers_are_off_but_not_deleted(sid):
    source = SOURCES[sid]
    assert source['enabled'] is False and '26 Aralık 2026' in source['disabled_reason']
    if sid in CATALOG:
        assert CATALOG[sid]['status'] == 'retired'


def test_retired_hosts_are_no_longer_crawled():
    hosts = Fetcher(list(SOURCES.values())).hosts
    assert not hosts & {'www.urla.bel.tr', 'www.urla.gov.tr', 'www.urlaadahaber.com', 'www.urlaotbayrami.com',
                        'barbarosoyukfestivali.com.tr', 'www.guzelbahce.bel.tr', 'menderes.bel.tr', 'www.menderes.gov.tr'}
