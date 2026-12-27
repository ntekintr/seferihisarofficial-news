"""27 Dec 2026: Biletinial's ticket address ends in a session number.

The Event record of a show names its poster, but its `offers.url` became
`<show page>/19066343`. The reader compared it with the show page, read "no
poster" and the queued card never got its picture: the page went silent.
"""
import io
import json
from contextlib import closing
from datetime import timedelta
from unittest.mock import Mock

import pytest
from PIL import Image

from seferihisar.domain import digest, parse_date
from seferihisar.security import validate_state
from seferihisar.source_photo_retry import remember
from seferihisar.source_photos import NoArticleImage, SourcePhotos, candidate_urls
from seferihisar.source_readers import ticket_items
from seferihisar.store import Store

AT = parse_date('2026-12-27T17:00:00+03:00')
PAGE = 'https://biletinial.com/tr-tr/muzik/basbasa-band-alaturka-muzede-fasil-gecesi'
SESSION = PAGE + '/19066343'
POSTER = 'https://b6s54eznn8xq.merlincdn.net/Uploads/Films/basbasa-band-alaturka-muzede-fasil-gecesi-2026.jpg'
TITLE = 'BaşBaşa Band Alaturka – Müzede Fasıl Gecesi'
START = '2027-01-09T19:30:00+03:00'
BADEMLER = {'id': 'biletinial-bademler', 'name': 'Bademler Sanat Köyü — Biletinial etkinlikleri',
            'url': 'https://biletinial.com/tr-tr/mekan/bademler-sanat-koyu', 'kind': 'ticketing', 'enabled': True,
            'trusted': True, 'access': 'robots', 'expected_venue': 'Bademler Sanat Köyü'}


def record(offer=SESSION, image=POSTER, name=TITLE, start=START):
    """The live record's own shape, read on 27 Dec 2026."""
    value = {'@context': 'https://schema.org', '@type': 'Event', 'name': name, 'url': PAGE,
             'startDate': start, 'eventStatus': 'https://schema.org/EventScheduled',
             'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode',
             'description': 'Müzede fasıl gecesi.',
             'organizer': {'@type': 'Organization', 'name': 'Bademler Sanat Köyü'},
             'location': {'@type': 'Place', 'name': 'Bademler Sanat Köyü',
                          'address': {'@type': 'PostalAddress',
                                      'streetAddress': 'Bademler, Bademler Cd. No:8, 35432 Urla/İzmir',
                                      'addressLocality': 'İzmir', 'addressRegion': 'İzmir', 'addressCountry': 'TR'}},
             'offers': {'@type': 'Offer', 'url': offer, 'price': 560.0, 'priceCurrency': 'TRY',
                        'availability': 'https://schema.org/InStock', 'validFrom': start}}
    if image:
        value['image'] = image
    return value


def page(*records):
    scripts = ''.join(f'<script type="application/ld+json">{json.dumps(r)}</script>' for r in records)
    return f'<html><head><link rel="canonical" href="{PAGE}"></head><body><h1>{TITLE}</h1>{scripts}</body></html>'


def item():
    row, = ticket_items(page(record()), PAGE, BADEMLER)
    return {**row, 'id': digest(row['identity']), 'revision': 1, 'source_id': BADEMLER['id'],
            'source_name': BADEMLER['name'], 'status': 'scheduled'}


@pytest.fixture
def store(tmp_path):
    with closing(Store(tmp_path / 'state.sqlite')) as opened:
        yield opened


def photos(store, tmp_path, monkeypatch, html, at=AT):
    monkeypatch.setenv('SOURCE_PHOTOS_ENABLED', 'true')
    monkeypatch.setattr('seferihisar.event_image_text.validate', lambda *args, **kwargs: True)
    raw = io.BytesIO()
    Image.new('RGB', (800, 1100), '#553311').save(raw, 'JPEG')
    fetcher = Mock()
    fetcher.get.return_value = (html, PAGE)
    fetcher.image.return_value = (raw.getvalue(), POSTER)
    return SourcePhotos(store, at, tmp_path / 'photos', [BADEMLER], fetcher=fetcher), fetcher


def test_the_numbered_ticket_address_is_the_same_shows_session():
    assert item()['url'] == PAGE
    assert candidate_urls(page(record()), PAGE, item(), BADEMLER) == [POSTER]


@pytest.mark.parametrize('offer', [PAGE, PAGE + '/'])
def test_the_earlier_address_without_a_number_still_binds(offer):
    assert candidate_urls(page(record(offer=offer)), PAGE, item(), BADEMLER) == [POSTER]


@pytest.mark.parametrize('offer', [
    SESSION + '?ref=1', SESSION + '?', SESSION + '#bilet', PAGE + '?seans=19066343',
    SESSION.replace('https://biletinial.com', 'https://example.org'),
    SESSION.replace('https://biletinial.com', 'https://biletinial.com.example.org'),
    SESSION.replace('https://biletinial.com', 'https://www.biletinial.com'),
    SESSION.replace('https://biletinial.com', 'https://biletinial.com:8443'),
    SESSION.replace('https://biletinial.com', 'https://user@biletinial.com'),
    SESSION.replace('https:', 'http:'),
    'https://biletinial.com/tr-tr/muzik/baska-bir-konser/19066343',
    PAGE + '-2/19066343', PAGE.replace('/muzik/', '/tiyatro/') + '/19066343',
    PAGE + '/seans/19066343', SESSION + '/1', SESSION + '/', PAGE + '/19066343a', PAGE + '/bilet',
    PAGE + '/١٢٣'])
def test_any_other_address_is_not_this_session(offer):
    with pytest.raises(ValueError, match='No session artwork|Article identity mismatch'):
        candidate_urls(page(record(offer=offer)), PAGE, item(), BADEMLER)


def test_the_number_does_not_replace_the_name_host_or_single_poster_rules():
    exact = record()
    with pytest.raises(NoArticleImage):
        candidate_urls(page({**exact, 'image': None}, record(name='Başka Konser', start='2027-01-16T19:30:00+03:00')), PAGE, item(), BADEMLER)
    with pytest.raises(ValueError, match='No exact session artwork') as refusal:
        candidate_urls(page(record(image='https://cdn.example.org/poster.jpg')), PAGE, item(), BADEMLER)
    assert not isinstance(refusal.value, NoArticleImage)
    second = record(offer=PAGE + '/19066344', image=POSTER.replace('2026', '2027'), start='2027-01-16T19:30:00+03:00')
    with pytest.raises(ValueError, match='No exact session artwork'):
        candidate_urls(page(exact, second), PAGE, item(), BADEMLER)


def test_only_biletinial_sources_read_the_number():
    from seferihisar.source_photo_data import biletinial_session_offer
    assert biletinial_session_offer('biletinial-bademler', PAGE, SESSION)
    for source_id in ('bubilet', 'izmir-art', 'seferihisar-calendar', None):
        assert not biletinial_session_offer(source_id, PAGE, SESSION)
    assert not biletinial_session_offer('biletinial-bademler', PAGE + '?a=1', SESSION)
    assert not biletinial_session_offer('biletinial-bademler', 'https://biletinial.com/', 'https://biletinial.com/1')


def test_a_wait_written_by_the_old_reader_does_not_hold_the_poster(store, tmp_path, monkeypatch):
    row = item()
    remember(store, row, AT - timedelta(hours=1), 'no_image')
    reader, _ = photos(store, tmp_path, monkeypatch, page(record()))
    post = {'id': 'a' * 24, 'item_id': row['id'], 'revision': 1, 'status': 'prepared'}
    assert list(reader.for_post(post, {row['id']: row})) == [0] and reader.stats['cooldown'] == 0
    assert json.loads(store.rows('SELECT payload FROM source_photos')[0]['payload'])['image_url'] == POSTER
    assert store.rows('SELECT * FROM source_photo_retries') == []
    validate_state(store.path)


def test_a_show_without_a_poster_is_read_once_more_and_then_waits_six_hours(store, tmp_path, monkeypatch):
    row, bare = item(), page(record(image=None))
    remember(store, row, AT - timedelta(hours=1), 'no_image')
    reader, fetcher = photos(store, tmp_path, monkeypatch, bare)
    assert reader.image(row) is None and fetcher.get.call_count == 1 and row['id'] not in reader.unsettled
    assert [r['stage'] for r in store.rows('SELECT stage FROM source_photo_retries')] == ['no_session_poster']
    validate_state(store.path)
    for hours, reads in ((5, 0), (6, 1)):
        later, fetcher = photos(store, tmp_path, monkeypatch, bare, AT + timedelta(hours=hours))
        assert later.image(row) is None and fetcher.get.call_count == reads
        assert later.stats['cooldown'] == 1 - reads and row['id'] not in later.unsettled


def test_every_other_sources_no_image_wait_is_kept(store, tmp_path, monkeypatch):
    calendar = {'id': 'seferihisar-calendar', 'name': 'Belediye', 'kind': 'municipal_calendar', 'enabled': True,
                'url': 'https://seferihisar.bel.tr/etkinlikler', 'trusted': True, 'access': 'robots'}
    row = {**item(), 'source_id': calendar['id'], 'url': 'https://seferihisar.bel.tr/etkinlik/konser'}
    remember(store, row, AT - timedelta(hours=1), 'no_image')
    _, fetcher = photos(store, tmp_path, monkeypatch, page(record()))
    reader = SourcePhotos(store, AT, tmp_path / 'photos', [calendar], fetcher=fetcher)
    assert reader.image(row) is None and reader.stats['cooldown'] == 1
    fetcher.get.assert_not_called()


def test_the_posters_credit_line_does_not_make_the_event_card_stale():
    """The credit is added when the poster is bound; every other change still stops the card."""
    from seferihisar.editor import caption
    from seferihisar.media_caption import photo_credit_caption
    from seferihisar.quality import publication_copy_reason
    from seferihisar.schedule import slide_body
    row = item()
    plain = caption(row, TITLE)
    post = {'kind': 'announcement', 'item_id': row['id'], 'title': TITLE, 'caption': plain,
            'slides': [{'title': TITLE, 'body': slide_body(row)}]}
    credited = photo_credit_caption(plain, 'Biletinial')
    assert credited != plain and '\nFotoğraf: Biletinial' in credited
    assert publication_copy_reason(post, {row['id']: row}) is None
    assert publication_copy_reason({**post, 'caption': credited}, {row['id']: row}) is None
    for changed in ({'caption': credited.replace('19:30', '22:30')}, {'caption': credited + ' ek'},
                    {'caption': credited, 'slides': [{'title': TITLE, 'body': 'eski'}]}):
        assert publication_copy_reason({**post, **changed}, {row['id']: row}) == 'event_metadata_stale'
