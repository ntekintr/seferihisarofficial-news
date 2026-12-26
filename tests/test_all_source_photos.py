"""24 Dec 2026: the owner's photo permission covers every source.

The owner's words in the office chat (24 Dec 2026): "Diğerlerinden de izin
aldım", "Tüm kaynaklardan fotoğraf iznimiz var", "Tüm mevcut kaynaklar bugün ki
ler dahil".

- One recorded permission (config/photo_permission.json) names every source's
  credit; a card with any source's photograph prints "Fotoğraf: <kaynak>" or waits.
- Photographs still come only from the source's own page and its reviewed image
  host: Ege Telgraf, Ege'de Son Söz and İz Gazete open their own tenants.
- robots.txt, size, identity, CLIP/OCR, district and same-story rules unchanged.
"""
import io
import json
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from PIL import Image

from seferihisar.domain import parse_date
from seferihisar.media_caption import missing_required_credit, photo_credit_caption
from seferihisar.source_photo_data import IMAGE_ORIGINS, approved_image_url, delivery_sources
from seferihisar.source_photos import PHOTO_PERMISSION, SourcePhotos, photo_credits
from seferihisar.store import Store

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {s['id']: s for s in json.loads((ROOT / 'config/sources.json').read_text(encoding='utf8'))}
RECORD = json.loads(PHOTO_PERMISSION.read_text(encoding='utf8'))
AT = parse_date('2026-12-24T12:00:00+03:00')


def test_one_record_in_the_owners_words_names_every_sources_credit():
    assert RECORD['recorded_on'] == '2026-12-24' and RECORD['granted_by'].startswith('Sahip')
    for words in ('Diğerlerinden de izin aldım', 'Tüm kaynaklardan fotoğraf iznimiz var',
                  'Tüm mevcut kaynaklar bugün ki ler dahil'):
        assert words in RECORD['owner_statement']
    # 26 Dec 2026: sources added after the statement wait for their own permission.
    assert set(photo_credits()) == {sid for sid, s in SOURCES.items() if not s.get('photos_pending_permission')}
    assert photo_credits()['haberler'] == 'Haberler.com' and photo_credits()['egede-son-soz'] == "Ege'de Son Söz"
    assert photo_credits()['instagram-mhahaber'] == 'MHA Haber' and photo_credits()['biletinial-sahne'] == 'Biletinial'


@pytest.mark.parametrize('broken', [
    lambda r: r.pop('owner_statement'),
    lambda r: r.update(recorded_on=' '),
    lambda r: r['credits'].update(haberler='Haberler.com\nFotoğraf: başka'),
    lambda r: r.update(credits=['Haberler.com']),
])
def test_a_damaged_record_stops_the_run(tmp_path, broken):
    record = json.loads(json.dumps(RECORD))
    broken(record)
    path = tmp_path / 'photo_permission.json'
    path.write_text(json.dumps(record), encoding='utf8')
    with pytest.raises(ValueError, match='photo permission'):
        photo_credits(path)


PAGES = {'ege-telgraf': 'https://www.egetelgraf.com/seferihisar-da-denetim-yapildi',
         'egede-son-soz': 'https://www.egedesonsoz.com/seferihisar-da-yeni-yil-denetimi',
         'iz-gazete': 'https://www.izgazete.net/seferihisar-sokak-hayvanlari-yasam-alani'}
PHOTOS = {'ege-telgraf': 'https://egetelgrafcom.teimg.com/crop/1280x720/egetelgraf-com/uploads/2026/12/d-e-n-e-t-i-m1.jpg',
          'egede-son-soz': 'https://egedesonsozcom.teimg.com/crop/1280x720/egedesonsoz-com/uploads/2026/12/images-19-4.jpg',
          'iz-gazete': 'https://izgazetenet.teimg.com/izgazete-net/uploads/2026/12/yasam-alani.webp'}


@pytest.mark.parametrize('sid', list(PAGES))
def test_each_local_paper_opens_only_its_own_tenant(sid):
    assert approved_image_url(sid, PAGES[sid], PHOTOS[sid])
    for other in PAGES:
        if other != sid:
            assert not approved_image_url(sid, PAGES[sid], PHOTOS[other])
    assert not approved_image_url(sid, PAGES[sid], PHOTOS[sid] + '?w=1')
    host = urlsplit(PHOTOS[sid]).hostname
    assert not approved_image_url(sid, PAGES[sid], f'https://{host}/assets/logo.png')
    assert not approved_image_url('haberturk', 'https://www.haberturk.com/x', PHOTOS[sid])
    cdns = {urlsplit(row['url']).hostname: row for row in delivery_sources(SOURCES)}
    assert cdns[host]['allow_missing_robots'] is False and IMAGE_ORIGINS[sid][1] == host


def test_haberler_keeps_its_photo_rule_and_now_needs_a_credit():
    assert IMAGE_ORIGINS['haberler'] == ('www.haberler.com', 'foto.haberler.com',
                                         r'/haber/\d{4}/\d{2}/\d{2}/[a-z0-9_-]+\.(?:jpe?g|png|webp)')
    assert photo_credits()['haberler'] == 'Haberler.com'


def jpeg():
    raw = io.BytesIO()
    Image.new('RGB', (1280, 720), '#556677').save(raw, 'JPEG')
    return raw.getvalue()


@pytest.fixture
def store(tmp_path):
    with closing(Store(tmp_path / 'state.sqlite')) as opened:
        yield opened


TITLE = 'Yeni yıl öncesi Seferihisar’da denetim!'


def page():
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'NewsArticle', 'headline': TITLE,
                     'datePublished': '2026-12-24T09:00:00+03:00', 'image': PHOTOS['egede-son-soz'],
                     'articleBody': 'Seferihisar Belediyesi zabıta ekipleri yılbaşı öncesi işletmelerde denetim yaptı.'},
                    ensure_ascii=False)
    return f'''<html><head><link rel="canonical" href="{PAGES['egede-son-soz']}">
<meta property="og:image" content="{PHOTOS['egede-son-soz']}"><meta property="og:title" content="{TITLE}">
<script type="application/ld+json">{ld}</script></head><body><h1>{TITLE}</h1>
<p>Seferihisar Belediyesi zabıta ekipleri yılbaşı öncesi işletmelerde denetim yaptı.</p></body></html>'''


def test_an_ordinary_sources_photo_is_bound_with_its_credit(store, tmp_path, monkeypatch):
    monkeypatch.setenv('SOURCE_PHOTOS_ENABLED', 'true')
    monkeypatch.setattr('seferihisar.source_photos.validate_news_photo', lambda *args: None)
    url = PAGES['egede-son-soz']
    store.upsert({'kind': 'news', 'category': 'municipality', 'source_id': 'egede-son-soz', 'source_name': "Ege'de Son Söz",
                  'url': url, 'identity': url, 'sources': [url], 'title': TITLE,
                  'description': 'Seferihisar Belediyesi zabıta ekipleri yılbaşı öncesi işletmelerde denetim yaptı.',
                  'published_at': '2026-12-24T09:00:00+03:00'}, AT.isoformat())
    item = store.items()[0]
    fake = Mock()
    fake.get.side_effect = lambda u: (page(), u)
    fake.image.side_effect = lambda u: (jpeg(), u)
    photos = SourcePhotos(store, AT, tmp_path / 'photos', [SOURCES['egede-son-soz']], fetcher=fake)
    post = {'id': 'c' * 24, 'kind': 'news', 'status': 'prepared', 'item_id': item['id'], 'revision': item['revision']}
    assert photos.for_post(post, {item['id']: item})
    assert json.loads(store.rows('SELECT payload FROM source_photos')[0]['payload'])['image_url'] == PHOTOS['egede-son-soz']
    assert photos.required_credit(post) == photos.credit(post) == "Ege'de Son Söz"
    caption = 'Denetim yapıldı.\n\nKaynak: Ege\'de Son Söz\n' + url + '\n\n#seferihisar'
    credited = photo_credit_caption(caption, photos.credit(post))
    assert "\nFotoğraf: Ege'de Son Söz\n" in credited and not missing_required_credit(credited, "Ege'de Son Söz")
    assert missing_required_credit('Denetim yapıldı.\n\n#seferihisar', "Ege'de Son Söz")
