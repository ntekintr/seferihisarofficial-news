"""30 Dec 2026, owner: "tüm kodları baştan sona ... analiz et, eksik ve hataları düzelt".

Found by reading every source live and comparing what was held with why.
"""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from seferihisar.city_features import remaining
from seferihisar.collect import structured
from seferihisar.domain import TZ, normalized, sensitive
from seferihisar.editorial_voice import neutral_body, neutral_terms, neutral_title, source_voice, without_subheadings
from seferihisar.instagram import MetaAPIError, publish_one
from seferihisar.operations import failed, safe_result
from seferihisar.political import reason as political_reason
from seferihisar.schedule import prepare
from seferihisar.source_photos import SourcePhotos, photo_credits
from seferihisar.source_readers import shown_clock
from seferihisar.store import Store

SOURCES = {s['id']: s for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
SITE = 'https://example.org/'


@pytest.mark.parametrize('text,held', [
    ('Üniversitenin Bilgisayar Mühendisliği Bölümü öğrencileri ödül aldı.', False),
    ('Yeni yol, mahalleyi ikiye böldü.', False), ('Herkes bu imkândan istifade edebilecek.', False),
    ('İddialı ekip sahaya çıktı.', False), ('Araştırma hücre ölümünü inceliyor.', False),
    ('Kuruyemiş seçiminde tazeliğe dikkat edilmeli.', False),
    ('Kazada bir kişi öldü.', True), ('Ölüm haberi ilçeyi üzdü.', True), ('Müdür istifa etti.', True),
    ('İddiaları reddetti.', True), ('Yerel seçim takvimi açıklandı.', True)])
def test_a_harmless_word_that_contains_a_sensitive_one_is_not_held(text, held):
    assert sensitive({'title': 'Yerel haber', 'description': text}) is held


def test_a_ceremonys_guest_list_is_not_politics_but_party_news_is():
    ceremony = {'kind': 'news', 'title': '29 Ekim coşkuyla kutlandı', 'url': 'https://example.org/a',
                'description': 'Törene Kaymakam, siyasi parti ilçe başkanları ve muhtarlar katıldı.'}
    assert not sensitive(ceremony) and political_reason(ceremony) is None
    talks = {**ceremony, 'title': 'Görüşme yapıldı', 'description': 'Siyasi parti temsilcileri ortak listeyi görüştü.'}
    assert sensitive(talks) and political_reason(talks) == 'political_review_required'
    headline = {**ceremony, 'title': 'Siyasi parti temsilcileri buluştu'}
    assert sensitive(headline) and political_reason(headline) == 'political_review_required'


@pytest.mark.parametrize('text,neutral', [
    ('Hasta yakınlarımıza ve sağlık çalışanlarımıza bilgi verildi.', 'Hasta yakınlarına ve sağlık çalışanlarına bilgi verildi.'),
    ('Öğrencilerimizin başarısı', 'Öğrencilerin başarısı'), ('ÖĞRENCİLERİMİZİN BAŞARISI', 'ÖĞRENCİLERİN BAŞARISI'),
    ('Tüm vatandaşlarımıza duyurulur', 'Tüm vatandaşlara duyurulur'),
    ('İlçemizde kar yağışı', 'İlçede kar yağışı')])
def test_institutional_possessives_become_neutral_turkish(text, neutral):
    assert neutral_terms(text) == neutral and not source_voice(neutral_terms(text))


@pytest.mark.parametrize('text', ['Hepimiz biriz.', 'Öğrencilerle buluştuk.', 'Kermeste emeğimiz var.'])
def test_a_first_person_claim_is_still_the_sources_voice(text):
    assert source_voice(neutral_terms(text))


def test_a_quotation_cut_by_the_excerpt_is_still_a_quotation():
    cut = 'Başkan projeyi anlattı. Başkan, “Bu projeyi hep birlikte tamamlayacağız, şehrimize…'
    assert not source_voice(cut) and 'Kaynak açıklamasında' not in neutral_body(cut)
    # An opening mark that is never closed in a complete text hides nothing.
    assert source_voice('Başkan “projeyi anlattı. Biz de katıldık.')


def test_a_ticketed_plays_plot_is_fiction():
    play = {'kind': 'event', 'category': 'theatre', 'title': 'Suç ve Ceza', 'description': 'Bir cinayetin ardından mahkeme.',
            'url': 'https://biletinial.com/tr-tr/tiyatro/suc-ve-ceza'}
    assert not sensitive(play)
    assert sensitive({**play, 'url': 'https://example.org/oyun'}) and sensitive({**play, 'kind': 'news'})


def test_the_panel_counts_the_city_series_entries_left(tmp_path):
    store = Store(tmp_path / 's.sqlite')
    try:
        bank = {'entries': [{'id': 'a-1', 'format': 'feed'}, {'id': 'b-1', 'format': 'story'}, {'id': 'b-2', 'format': 'story'}]}
        assert remaining(store, bank) == {'feed': 1, 'story': 2}
        store.db.execute("INSERT INTO city_features VALUES('b-1','story','2026-12-14','published','2026-12-14T20:30:00+03:00','1','2')")
        assert remaining(store, bank) == {'feed': 1, 'story': 1}
    finally:
        store.close()


ROW = normalized('OCA 29 İzmir Cuma 2027 · 19:30 Bademler Sanat Köyü Organizasyon OCA 30 İzmir Cumartesi 2027 · 16:30 Bademler Sanat Köyü')


@pytest.mark.parametrize('day,hour,shown', [(29, 22, 19), (29, 19, 19), (30, 19, 16), (28, 22, None)])
def test_the_renewed_session_row_corrects_a_clock_three_hours_ahead(day, hour, shown):
    clock = shown_clock(ROW, datetime(2027, 1, day, hour, 30, tzinfo=TZ), 'Bademler Sanat Köyü')
    assert (clock and clock.hour) == shown


def meta(left=50, refuse=None):
    value = Mock()
    value.enabled.return_value = True
    value.account = '1234'
    value.session.head.return_value = SimpleNamespace(status_code=200, headers={'Content-Type': 'image/jpeg'})
    value.container.return_value = '1850'
    value.quota_left.return_value = left
    value.call.return_value = {'id': '77'}
    value.call.side_effect = refuse
    return value


@pytest.fixture
def ready(store, event, at):
    store.upsert(event, at.isoformat())
    prepare(store, at)
    return {p['id']: {'feed': [f"media/{p['id']}/feed-1.jpg"], 'story': [f"media/{p['id']}/story-1.jpg"]} for p in store.posts()}


def refusal(code, subcode):
    return MetaAPIError(SimpleNamespace(status_code=400, json=lambda: {'error': {'code': code, 'error_subcode': subcode}}))


def test_a_full_daily_limit_keeps_the_card_waiting(store, at, ready):
    api = meta(1)
    assert publish_one(store, at, SITE, ready, adapter=api) == {'status': 'quota_full'}
    api.container.assert_not_called()
    assert publish_one(store, at, SITE, ready, adapter=meta(None, refusal(9, 2207042))) == {'status': 'quota_full'}
    assert not [p for p in store.posts() if p['status'] in ('publishing', 'uncertain')]
    assert publish_one(store, at, SITE, ready, adapter=meta())['status'] == 'published'


def test_every_other_refusal_still_closes_the_claim(store, at, ready):
    assert publish_one(store, at, SITE, ready, adapter=meta(None, refusal(4, 2207042)))['status'] == 'uncertain'
    result = safe_result({'status': 'quota_full'})
    assert result == {'status': 'quota_full'} and not failed(result)


def test_ilkses_lends_its_photograph_once_its_permission_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv('SOURCE_PHOTOS_ENABLED', 'true')
    source, url = SOURCES['ilkses'], 'https://ilkses.com.tr/izmir/seferihisar-in-cinarlari-sahneye-cikti-472475'
    body = 'Seferihisar Belediyesi Yaş Alma Merkezi üyeleri yıl sonu gecesinde sahneye çıktı.'
    html = f'''<html><head><meta name="datePublished" content="2026-12-24T15:03:36+03:00"></head><body>
<h1 class="ip-art__title">Seferihisar’ın çınarları sahneye çıktı</h1><div class="ip-art__body"><p>{body}</p></div></body></html>'''
    item, = structured(html, url, source)
    assert (item['title'], item['published_at'][:10], item['url']) == ('Seferihisar’ın çınarları sahneye çıktı', '2026-12-24', url)
    store = Store(tmp_path / 's.sqlite')
    try:
        photos = SourcePhotos(store, datetime(2026, 12, 29, tzinfo=TZ), tmp_path, list(SOURCES.values()))
        assert 'ilkses' in photos.sources and photo_credits()['ilkses'] == source['photo_permission']['credit'] == 'İLKSES'
        assert source['photo_permission']['owner_statement'].endswith('Sahip: "İznim var"')
        assert source['photo_check'] == 'photograph_only'  # no lettered covers
    finally:
        store.close()


def test_a_camera_original_is_reduced_instead_of_refused():
    import io
    from PIL import Image
    from seferihisar.collect import MAX_BYTES, MAX_PICTURE_BYTES
    from seferihisar.source_photos import cleaned_photo
    assert MAX_BYTES == 2_000_000 < 8_093_500 < MAX_PICTURE_BYTES
    raw = io.BytesIO()
    Image.effect_noise((4800, 3200), 60).convert('RGB').save(raw, format='JPEG', quality=80)
    assert len(raw.getvalue()) > MAX_BYTES
    with Image.open(io.BytesIO(cleaned_photo(raw.getvalue()))) as image:
        assert image.size == (768, 512) and image.format == 'JPEG' and not image.getexif()


# 30 Dec 2026: real stored stories of both cities.
@pytest.mark.parametrize('text,expected', [
    ('SDÜ dikkat çekti. DEZAVANTAJLI GRUPLARA YÖNELİK FAALİYETLERDE TÜRKİYE BİRİNCİSİ SDÜ, dezavantajlı gruplara ulaştı.',
     'SDÜ dikkat çekti. SDÜ, dezavantajlı gruplara ulaştı.'),
    ('Dikkatli olunması istendi. SÜRÜCÜLERİN TEDBİRLİ OLMASI İSTENDİ Özellikle Antalya yönünde hız düşürülmeli.',
     'Dikkatli olunması istendi. Özellikle Antalya yönünde hız düşürülmeli.'),
    ('Şampiyon oldular. FİNALLERDE RAKİPLERİNE ŞANS TANIMADILAR 65 kilo finalinde Cansu Aksoy kazandı.',
     'Şampiyon oldular. 65 kilo finalinde Cansu Aksoy kazandı.'),
    ('Fuar gezildi. ÇİFTÇİLERLE TEK TEK İLGİLENDİ IYAŞ Tarım Genel Müdürü konuştu.',
     'Fuar gezildi. IYAŞ Tarım Genel Müdürü konuştu.')])
def test_page_subheading_leaves_the_prose(text, expected):
    assert neutral_body(text) == expected


@pytest.mark.parametrize('text', [
    'Ziyaret yapıldı. KARŞILIKLI SAYGI VE DİYALOG VURGUSU HİZMET-İŞ Sendikası Başkanı konuştu.',
    'Şenlik sona erdi. ÇİFTÇİLERLE TEK TEK İLGİLENDİ XYZ Tarım bölümü sorumlusu konuştu.',
    'Fuar duyuruldu. FUAR İÇİN GERİ SAYIM BAŞLADI 23, 24 ve 25 Ekim 2026 günlerinde açık.',
    'Sergi açıldı. ANADOLU KÜLTÜR VE SANAT EVİ kapılarını açtı.',
    'Konuk belli oldu. PROF. DR. AYŞE YILMAZ Isparta’da konuşacak.',
    'Pankartta “Yeter. ARTIK BU YOL HEMEN YAPILSIN Diyoruz” yazdı.',
    'Aranıyor. GÖREN, BULAN OLURSA ACİLEN **Numaraya ulaşsın.'])
def test_uncertain_capitals_are_left_as_written(text):
    assert without_subheadings(text) == text


def test_a_demand_in_a_headline_is_shown_as_the_source_s_words():
    title = 'CUMHURİYET CADDESİ’NİN YENİLENEN YÜZÜ BİNA CEPHELERİYLE TAMAMLANMALIDIR'
    assert neutral_title(title) == 'Kaynak başlığı: “' + title + '”'
    for plain in ('Başkan: Erişim engellenmeli', '“Perakende Yasası Artık Çıkarılmalı”', 'Yeni okulun temeli',
                  'Isparta’nın yeni ilçe adayı Elmalı', 'Cumhuriyet Caddesi yenilendi'):
        assert neutral_title(plain) == plain
