"""24 Dec 2026: agency sources for Seferihisar.

The owner's words in the office chat (24 Dec 2026): "İzin aldım dha dan sorun
yok. Isparta ve Seferihisar için takip e al bunları", "Evet izin fotoğrafları da
kullanmayı kapsıyor", "Diğerlerinden de izin aldım", "Tüm kaynaklardan fotoğraf
iznimiz var".

- DHA's Seferihisar reader stays; its permission is recorded.
- Sondakika.com's Seferihisar page joins Haberler.com's (same publisher group).
- MHA Haber (Mahluklar Haber Ajansı) on Instagram: a national account, so only
  posts with Seferihisar evidence; its lettered design cards are refused.
- Photographs: each publisher's own image host and path, always credited.
- One agency report from several sites goes out once.
"""
import io
import json
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from PIL import Image

from seferihisar import instagram_source_photos as photos
from seferihisar import instagram_sources as captions
from seferihisar.district import reason
from seferihisar.domain import digest, parse_date
from seferihisar.image_safety import IllustrationTextRejected
from seferihisar.media_caption import missing_required_credit, photo_credit_caption
from seferihisar.publication_policy import duplicate_reason
from seferihisar.same_story import same_report
from seferihisar.schedule import queue_item
from seferihisar.source_photo_data import PHOTO_CREDITS, approved_image_url, delivery_sources
from seferihisar.source_photos import SourcePhotos
from seferihisar.store import Store

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {s['id']: s for s in json.loads((ROOT / 'config/sources.json').read_text(encoding='utf8'))}
CATALOG = {e['id']: e for e in json.loads((ROOT / 'config/source_catalog.json').read_text(encoding='utf8'))}
AT = parse_date('2026-12-24T16:00:00+03:00')
MHA = SOURCES['instagram-mhahaber']
CDN = 'https://scontent-ams2-1.cdninstagram.com/v/t51.123/mha.jpg?oh=EPHEMERAL&oe=abc&_nc_cat=1'


# --- Registry ------------------------------------------------------------------

def test_sources_and_catalog_record_the_owners_permission():
    dha = SOURCES['dha']
    assert dha['url'] == 'https://www.dha.com.tr/haberleri/seferihisar' and dha['local_links_only'] is True
    record = dha['access_permission']
    assert record['recorded_on'] == '2026-12-24' and record['granted_by'].startswith('Sahip')
    assert 'İzin aldım dha dan sorun yok' in record['owner_statement']
    assert 'Evet izin fotoğrafları da kullanmayı kapsıyor' in record['owner_statement']
    assert 'İzin aldım dha dan sorun yok' in CATALOG['dha']['note']
    for sid, credit in (('sondakika', 'Sondakika.com'), ('instagram-mhahaber', 'MHA Haber'), ('dha', 'DHA')):
        assert SOURCES[sid]['photo_permission']['credit'] == PHOTO_CREDITS[sid] == credit
        assert SOURCES[sid]['photo_permission']['recorded_on'] == '2026-12-24'
        assert CATALOG[sid]['status'] == 'connected'
    assert 'Tüm kaynaklardan fotoğraf iznimiz var' in SOURCES['sondakika']['photo_permission']['owner_statement']


def test_sondakika_reads_only_its_seferihisar_page():
    source = SOURCES['sondakika']
    assert source['kind'] == 'html' and source['access'] == 'robots'
    assert source['listing_urls'] == ['https://www.sondakika.com/seferihisar/']
    import re
    pattern = re.compile(source['detail_url_pattern'])
    assert pattern.search('/spor/haber-imren-alacatispor-seferihisar-da-1-0-kazanarak-ust-20544713/')
    assert not pattern.search('/seferihisar/') and not pattern.search('/ara/?q=seferihisar')


def test_mha_is_a_quiet_national_account_read_through_the_api():
    assert (MHA['kind'], MHA['access'], MHA['instagram_username'], MHA['enabled']) == ('instagram_api', 'api', 'mhahaber', True)
    assert MHA['quiet_after_hours'] == 720 and MHA['photo_check'] == 'photograph_only'
    assert 'Business Discovery' in CATALOG['instagram-mhahaber']['note']


# --- MHA locality ----------------------------------------------------------------

def post(caption, code='ABC123456', media_id='12345678901234567'):
    return {'id': media_id, 'media_type': 'IMAGE', 'media_url': CDN, 'caption': caption,
            'permalink': f'https://www.instagram.com/p/{code}/', 'timestamp': AT.isoformat()}


LOCAL = ('Seferihisar’da Sığacık Kalesi çevresinde restorasyon başladı\n'
         'Seferihisar Belediyesi, Sığacık Kalesi surlarında restorasyon çalışmasının başladığını duyurdu.')
NATIONAL = ('KAAN prototipi ikinci test uçuşunu tamamladı\n'
            'Milli muharip uçak KAAN, Ankara’daki test merkezinden kalkarak ikinci uçuşunu başarıyla tamamladı.')
SANLIURFA = ('Şanlıurfa’da sağanak sonrası su baskınları\n'
             'Şanlıurfa’nın Eyyübiye ilçesinde etkili olan sağanak nedeniyle bazı evleri su bastı.')
IZMIR = ('İzmir’de toplu ulaşıma yeni düzenleme\n'
         'İzmir Büyükşehir Belediyesi, metro ve otobüs seferlerinde yılbaşı düzenlemesini açıkladı.')
MEETING = ('Seferihisar’da muhtarlar bir araya geldi\n'
           'Toplantıda Seferihisar mahallelerinin ihtiyaçları görüşüldü.')
URLA = ('Urla’da orman yangını kontrol altına alındı\n'
        'İzmir’in Urla ilçesinde çıkan orman yangını ekiplerin müdahalesiyle kontrol altına alındı.')


def items_for(*captions_):
    data = {'username': 'mhahaber', 'media': {'data': [post(c, f'ABC12345{i}', f'1234567890123456{i}')
                                                       for i, c in enumerate(captions_)]}}
    return captions.caption_items(data, MHA, AT)


def test_a_seferihisar_post_is_taken():
    [item] = items_for(LOCAL)
    assert item['source_id'] == 'instagram-mhahaber' and 'Sığacık' in item['title']
    assert reason(item) is None


def test_national_and_izmir_posts_without_seferihisar_are_not():
    assert items_for(NATIONAL, SANLIURFA, IZMIR) == []
    # A nearby district with a service topic passes the old caption gate, but
    # the owner's district rule (only Seferihisar) still keeps it out.
    for item in items_for(URLA):
        assert reason(item) is not None


# --- Photographs -----------------------------------------------------------------

DHA_PHOTO = 'https://image.dha.com.tr/i/dha/75/0x410/6b2cf0dadd42c6a78c7c528b.jpg'
SK_PHOTO = 'https://foto.sondakika.com/crop/740x0/webp/haber/2026/12/24/yalvac-ta-mandalina-yapraklarindan-cikan-akdeniz-20557508_7320_sd.jpg'
SK_BODY = 'https://foto.sondakika.com/haber/2026/12/24/yalvac-ta-mandalina-yapraklarindan-cikan-akde-2-20557508_o.jpg'


def test_each_publishers_own_photo_path_is_permitted():
    assert approved_image_url('dha', SOURCES['dha']['url'], DHA_PHOTO)
    assert approved_image_url('sondakika', SOURCES['sondakika']['url'], SK_PHOTO)
    assert approved_image_url('sondakika', SOURCES['sondakika']['url'], SK_BODY)
    # 20 Dec: some files carry no picture number before the suffix.
    assert approved_image_url('sondakika', SOURCES['sondakika']['url'],
                              'https://foto.sondakika.com/crop/740x0/webp/haber/2026/12/20/imren-alacatispor-seferihisar-da-1-0-kazanara-20544713_sd.jpg')


@pytest.mark.parametrize('sid,url', [
    ('dha', 'https://static.dha.com.tr/images/dha/dha-logo.png'),
    ('dha', 'https://www.dha.com.tr/images/dha/dha-logo.png'),                                   # page host file
    ('dha', 'https://image.dha.com.tr/i/milliyet/75/0x0/6b2cf0dadd42c6a78c7c528b.jpg'),          # other tenant
    ('dha', 'https://image.dha.com.tr/i/dha/75/0x0/../6b2cf0dadd42c6a78c7c528b.jpg'),
    ('dha', DHA_PHOTO + '?w=1'),
    ('dha', SK_PHOTO),
    ('sondakika', 'https://www.sondakika.com/static/video-replay-2.png'),                       # page host icon
    ('sondakika', 'https://foto.sondakika.com/crop/290x141/webp/manset/2026/12/24/baska_20557237_53.jpg'),
    ('sondakika', 'https://foto.sondakika.com/crop/28x28/genel/uyeler/icon-user.jpg'),
    ('sondakika', DHA_PHOTO),
    ('haberler', DHA_PHOTO),                                                                     # another source
])
def test_other_paths_hosts_and_sources_stay_closed(sid, url):
    assert not approved_image_url(sid, SOURCES[sid]['url'], url)


def test_only_dhas_missing_image_robots_file_is_read_as_no_rules():
    cdns = {urlsplit(row['url']).hostname: row for row in delivery_sources(SOURCES)}
    assert cdns['image.dha.com.tr']['allow_missing_robots'] is True
    assert cdns['foto.sondakika.com']['allow_missing_robots'] is False


def test_a_card_without_the_credit_line_waits():
    caption = 'Sığacık Kalesi restorasyonu başladı.\n\nKaynak: MHA Haber\nhttps://www.instagram.com/p/ABC123456/\n\n#seferihisar'
    credited = photo_credit_caption(caption, 'MHA Haber')
    assert '\nFotoğraf: MHA Haber\n' in credited and not missing_required_credit(credited, 'MHA Haber')
    assert missing_required_credit(caption, 'MHA Haber')
    bare = 'Sığacık Kalesi restorasyonu başladı.\n\n#seferihisar'
    assert missing_required_credit(photo_credit_caption(bare, 'MHA Haber'), 'MHA Haber')
    assert not missing_required_credit(bare, None)


@pytest.fixture
def store(tmp_path):
    with closing(Store(tmp_path / 'state.sqlite')) as opened:
        yield opened


def jpeg():
    stream = io.BytesIO()
    Image.new('RGB', (1100, 650), '#938566').save(stream, 'JPEG')
    return stream.getvalue()


def mha_photo(tmp_path, monkeypatch, store):
    data = {'username': 'mhahaber', 'media': {'data': [post(MEETING)]}}
    items = captions.caption_items(data, MHA, AT)
    value = {'schema_version': 1, 'generated_at': AT.isoformat(), 'items': items,
             'health': [{'source_id': MHA['id'], 'checked_at': AT.isoformat(), 'status': 'ok', 'code': None, 'parsed': len(items)}]}
    path = tmp_path / 'public.json'
    path.write_text(json.dumps(value), encoding='utf8')
    monkeypatch.setattr(photos, 'read_account', Mock(return_value=data))
    monkeypatch.setattr(photos, 'safe_url', lambda url, hosts: url)
    response = Mock(status_code=200, headers={'Content-Type': 'image/jpeg'})
    response.iter_content.return_value = [jpeg()]
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    index, blobs = photos.build(path, [MHA], AT, graph=Mock(), images=Mock(get=Mock(return_value=response)))
    (tmp_path / 'photos').mkdir(exist_ok=True)
    for sha, image in blobs.items():
        (tmp_path / 'photos' / (sha.replace(':', '') + '.jpg')).write_bytes(image)
    (tmp_path / 'photos.json').write_text(json.dumps(index), encoding='utf8')
    found, checks = photos.consume_photos(path, [MHA], AT)
    assert found, 'the artifact holds the post photograph'
    store.upsert(items[0], AT.isoformat())
    item = store.items()[0]
    queue_item(store, item, 'news', AT, AT)
    card = store.posts()[0]
    monkeypatch.setenv('ILLUSTRATIONS_ENABLED', 'true')
    manager = SourcePhotos(store, AT, tmp_path / 'materialized', [MHA], instagram_photos=found, instagram_checks=checks)
    return manager, card, item


def test_mhas_lettered_design_card_is_refused_even_if_its_subject_matches(store, tmp_path, monkeypatch):
    # The subject crops alone would pass this card; the photograph check reads
    # the whole file for printed text first and refuses it.
    monkeypatch.setattr('seferihisar.visual_match._validate_crops', Mock(return_value={'subject': 'culture'}))
    monkeypatch.setattr('seferihisar.image_safety.validate_photo_not_text_graphic',
                        Mock(side_effect=IllustrationTextRejected('Headline graphic')))
    manager, card, item = mha_photo(tmp_path, monkeypatch, store)
    assert not manager.for_post(card, {item['id']: item}) and not store.rows('SELECT * FROM source_photos')


def test_mhas_photograph_is_bound_with_its_credit(store, tmp_path, monkeypatch):
    checked = Mock(return_value={'subject': 'article_photo'})
    monkeypatch.setattr('seferihisar.visual_match._validate_occasion', checked)
    manager, card, item = mha_photo(tmp_path, monkeypatch, store)
    assert list(manager.for_post(card, {item['id']: item})) == [0]
    assert checked.call_args[0][1] == 'article_photo'
    assert manager.required_credit(card) == manager.credit(card) == 'MHA Haber'


# --- One report, one card ----------------------------------------------------------

REPORT = ("Seferihisar'da oynanan bölgesel amatör lig maçında İmren Alaçatıspor, ev sahibi Seferihisarspor'u "
          "ikinci yarıda bulduğu golle 1-0 yendi. Konuk ekip bu sonuçla üst üste üçüncü galibiyetini aldı ve "
          "puanını yirmi ikiye yükseltti. Karşılaşmayı Seferihisar Atatürk Stadı'nda yaklaşık 300 taraftar izledi.")
FILLER = [
    ('Seferihisar’da mandalina hasadı sürüyor', 'Üreticiler satsuma mandalinasını toplamaya devam ediyor, fiyatlar geçen yıla göre yüksek.'),
    ('Sığacık’ta liman temizliği yapıldı', 'Dalgıçlar ve gönüllüler Sığacık limanında deniz dibinden atık çıkardı.'),
    ('Ürkmez sahilinde yürüyüş yolu yenilendi', 'Belediye ekipleri sahil boyunca yürüyüş yolunu ve aydınlatmayı yeniledi.'),
    ('Doğanbey’de kütüphane açıldı', 'Köy okulunun bir sınıfı çocuklar için kütüphaneye dönüştürüldü.'),
    ('Seferihisar’da kan bağışı kampanyası', 'Kızılay ekipleri ilçe meydanında kan bağışı için çadır kurdu.'),
    ('Ulamış’ta köy kahvesi yenilendi', 'Muhtarlık köy kahvesinin çatısını ve iç mekânını yeniledi.'),
]


def news_item(source_id, title, description, minutes=0):
    url = f'https://example.org/{source_id}/{digest(title)[:8]}'
    return {'kind': 'news', 'category': 'news', 'source_id': source_id, 'source_name': source_id, 'url': url,
            'sources': [url], 'title': title, 'description': description,
            'published_at': (AT - timedelta(hours=3) + timedelta(minutes=minutes)).isoformat()}


def with_ids(rows):
    return [dict(row, id=digest(row['url'])[:24]) for row in rows]


def test_haberler_and_sondakika_copies_of_one_report_are_one_story():
    hab = news_item('haberler', "İmren Alaçatıspor, Seferihisar'da 1-0 kazandı", REPORT)
    sk = news_item('sondakika', "İmren Alaçatıspor, Seferihisar'da üst üste üçüncü galibiyetini aldı", REPORT, 1)
    rewrite = news_item('ege-telgraf', 'Seferihisarspor evinde kaybetti',
                        'Yerel takımımız Seferihisarspor, Alaçatı ekibine karşı oynadığı maçta sahadan yenik ayrıldı.', 20)
    items = with_ids([news_item('iz-gazete', t, d, i) for i, (t, d) in enumerate(FILLER)] + [hab, sk, rewrite])
    hab, sk, rewrite = items[-3:]
    assert same_report(hab, sk, items) and same_report(sk, hab, items)
    assert not same_report(hab, rewrite, items)
    for a, b in zip(items[:6], items[1:6]):
        assert not same_report(a, b, items)


def queue(store, row, status='prepared'):
    key, _ = store.upsert(row, AT.isoformat())
    card = {'id': digest('post' + key)[:24], 'item_id': key, 'revision': 1, 'kind': 'news',
            'due_at': AT.isoformat(), 'title': row['title'], 'published_at': AT.isoformat(),
            'slides': [{'title': row['title'], 'body': row['description'][:120]}], 'category': 'news'}
    store.queue(card)
    if status != 'prepared':
        with store.db:
            store.db.execute('UPDATE posts SET status=? WHERE id=?', (status, card['id']))
    return card


def test_once_one_copy_is_out_the_other_waits(store):
    for i, (title, text) in enumerate(FILLER):
        store.upsert(news_item('iz-gazete', title, text, i), AT.isoformat())
    queue(store, news_item('haberler', "İmren Alaçatıspor, Seferihisar'da 1-0 kazandı", REPORT), 'published')
    sk = queue(store, news_item('sondakika', "İmren Alaçatıspor, Seferihisar'da üst üste üçüncü galibiyetini aldı", REPORT, 1))
    other = queue(store, news_item('ege-telgraf', 'Seferihisar’da yeni otobüs hattı',
                                   'ESHOT Seferihisar ile Urla arasında yeni bir otobüs hattını hizmete açtı.'))
    assert duplicate_reason(store, sk) == 'duplicate_story'
    assert duplicate_reason(store, other) is None
