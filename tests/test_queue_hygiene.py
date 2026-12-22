"""13 Dec 2026 health scan: queue hygiene, a stricter place rule for news, and
one safe retry of the research job's install steps."""
import json
from datetime import timedelta
from pathlib import Path

import pytest

from seferihisar.district import reason
from seferihisar.domain import local, parse_date
from seferihisar.operations import FAILURES, STATUSES
from seferihisar.schedule import prepare, queue_item
from seferihisar.timeliness import deadline_passed

AT = parse_date('2026-12-13T09:36:00+03:00')

# The queued card of 13 Dec 2026 (Habertürk, national feed), shortened.
TEKIRDAG = {
    'kind': 'news', 'category': 'family', 'source_id': 'haberturk', 'source_name': 'Habertürk',
    'title': "Tekirdağ'da Roman çocuk ve gençlere yönelik gölge mentörlük programı düzenlendi",
    'description': ("Tekirdağ 'da Roman Eylem Planı kapsamında Roman çocuk ve gençlere yönelik Süleymanpaşa "
                    "Sosyal Hizmet Merkezi Müdürlüğü'nce düzenlenen programda çocuklar, farklı meslek gruplarını "
                    "yakından tanıma fırsatı buldu. Süleymanpaşa Sosyal Hizmet Merkezi Müdürü Çağrı Özdere "
                    "öncülüğünde gerçekleştirilen program kapsamında çocuklar, Kaymakam'ı makamında ziyaret etti."),
    'url': 'https://www.haberturk.com/gundem/tekirdag-example', 'sources': ['https://www.haberturk.com/gundem/tekirdag-example'],
    'published_at': '2026-12-12T12:56:55+03:00',
}


def test_the_tekirdag_story_passed_the_old_rule_and_is_now_held():
    # A person called Özdere (a Menderes locality) plus a nearby topic word in
    # the full article made it "nearby" under domain.local.
    assert local(TEKIRDAG['title'] + ' ' + TEKIRDAG['description'] + ' etkinlik')
    assert reason(TEKIRDAG) == 'news_outside_district'
    assert 'news_outside_district' in STATUSES and 'news_outside_district' not in FAILURES


@pytest.mark.parametrize('title,description,expected', [
    # Seferihisar evidence keeps the existing rule, even beside another province.
    ('Seferihisarlı sporcu Ankara’da şampiyon oldu', 'Sığacık’ta antrenman yapan sporcu madalya aldı.', None),
    # 14 Dec 2026, "Sadece Seferihisar": nearby İzmir news is held too.
    ('Urla’da yol çalışması', 'Urla’da yol çalışması nedeniyle trafik düzenlemesi yapılacak.', 'news_outside_district'),
    ('Güzelbahçe’de konser', 'Güzelbahçe’de açık hava konseri düzenlenecek.', 'news_outside_district'),
    # A street named after a place is not that place.
    ('Seferihisar’da yol çalışması', 'Adnan Menderes Caddesi ve Manisa Sokak trafiğe kapatılacak.', None),
    ('Urla’da yol çalışması', 'Seferihisar Caddesi trafiğe kapatılacak.', 'news_outside_district'),
    # Another province with no Seferihisar evidence is held.
    ('Manisa’da festival', 'Özdere’den gelen ekip Manisa’daki festivale katıldı.', 'news_outside_district'),
    ('Urla’da konser', 'İstanbul Devlet Senfoni Orkestrası Urla’da konser verecek.', 'news_outside_district'),
])
def test_place_rule_for_news(title, description, expected):
    item = {'kind': 'news', 'category': 'news', 'title': title, 'description': description}
    assert reason(item) == expected


def test_real_seferihisar_and_service_items_are_not_caught():
    # Published 25 Nov 2026: Akarca is a Seferihisar locality (domain.PLACES).
    akarca = {'kind': 'news', 'category': 'news', 'title': 'Denizli’den Akarca’da hak sahiplerini sevindiren müjde',
              'description': 'Ruhsatın önündeki engeller kalktı.'}
    weather = {'kind': 'news', 'category': 'weather', 'source_id': 'mgm', 'title': 'Meteorolojik Uyarı',
               'description': 'Balıkesir’in kıyı kesimleri ile İzmir’in batı kıyıları (Karaburun, Çeşme, Urla) için uyarı.'}
    quake = {'kind': 'news', 'category': 'public', 'source_id': 'afad', 'title': 'AFAD kaydı: Ege Denizi',
             'description': 'Muğla ve Aydın kıyılarında hissedildi.'}
    assert reason(akarca) is None and reason(weather) is None and reason(quake) is None


def test_events_and_existing_codes_are_unchanged():
    # 14 Dec 2026: an event at another district's venue is held as well.
    event = {'kind': 'event', 'category': 'concert', 'title': 'Ankara’dan gelen grup sahnede',
             'location': 'Avlu Urla İzmir', 'description': 'Konser.'}
    assert reason(event) == 'event_outside_district'
    assert reason({**event, 'location': 'Sığacık Kaleiçi, Seferihisar'}) is None
    outage = {'kind': 'news', 'category': 'outage', 'title': 'Manisa’da elektrik kesintisi',
              'description': 'Manisa Yunusemre’de elektrik kesintisi yapılacak.'}
    assert reason(outage) == 'outage_outside_district'


def test_queued_card_is_held_by_code_not_by_a_manual_delete(store):
    store.upsert(TEKIRDAG, AT.isoformat())
    item = store.items()[0]
    queue_item(store, item, 'news', AT, AT)
    prepare(store, AT + timedelta(minutes=5))
    post = store.posts()[0]
    assert post['status'] == 'blocked_source'
    assert {'reason': 'news_outside_district'} in store.rows('SELECT reason FROM withheld')
    assert len(store.rows('SELECT * FROM posts')) == 1  # nothing deleted


@pytest.mark.parametrize('item,expected', [
    ({'kind': 'news', 'published_at': '2026-12-11T09:00:00+03:00'}, 'expired_news'),
    ({'kind': 'news', 'published_at': '2026-12-12T09:00:00+03:00'}, None),
    ({'kind': 'event', 'start': '2026-12-12T09:00:00+03:00', 'end': '2026-12-12T17:00:00+03:00', 'time_known': True}, 'expired_event'),
    ({'kind': 'event', 'start': '2026-12-14T09:00:00+03:00', 'end': '2026-12-14T17:00:00+03:00', 'time_known': True}, None),
    ({'kind': 'event', 'start': '2026-12-13T00:00:00+03:00', 'end': '2026-12-13T00:00:00+03:00', 'time_known': False}, None),
    ({'kind': 'event', 'start': '2026-12-12T00:00:00+03:00', 'end': '2026-12-12T00:00:00+03:00', 'time_known': False}, 'expired_event'),
    ({'kind': 'news', 'published_at': '2026-12-13T08:00:00+03:00', 'valid_until': '2026-12-13T09:00:00+03:00'}, 'expired_service_notice'),
])
def test_only_the_clock_decides_the_deadline(item, expected):
    assert deadline_passed(item, AT) == expected


def held_news(store, title, published):
    item = {**TEKIRDAG, 'title': title, 'description': 'Seferihisar’da kısa bir açıklama yapıldı.',
            'url': 'https://www.haberturk.com/gundem/' + str(abs(hash(title))),
            'published_at': published.isoformat()}
    item['sources'] = [item['url']]
    store.upsert(item, published.isoformat())
    stored = next(i for i in store.items() if i['title'] == title)
    queue_item(store, stored, 'news', published, published)
    return next(p for p in store.posts() if p['item_id'] == stored['id'])


def test_a_held_card_still_expires_when_its_story_is_old(store):
    # 13 Dec 2026: "0507 8937319" and similar cards from 15 Oct were still blocked_source.
    published = AT - timedelta(days=3)
    post = held_news(store, '0507 8937319', published)
    with store.db:
        store.db.execute("UPDATE posts SET status='blocked_source' WHERE id=?", (post['id'],))
    prepare(store, AT)
    assert store.rows('SELECT status FROM posts WHERE id=?', (post['id'],)) == [{'status': 'expired'}]


def test_a_future_power_cut_stays_queued_until_it_ends(store, event):
    # The seven "planlı elektrik kesintisi" rows of 13 Dec announce 14-15 Dec cuts:
    # they wait for their story day and are not stale.
    cut = {**event, 'category': 'outage', 'title': 'Seferihisar’da planlı elektrik kesintisi',
           'location': 'Seferihisar · Bengiler', 'start': '2026-12-14T09:00:00+03:00',
           'end': '2026-12-14T17:00:00+03:00', 'time_known': True, 'status': 'scheduled'}
    assert deadline_passed(cut, AT) is None
    assert deadline_passed(cut, parse_date('2026-12-14T17:00:00+03:00')) == 'expired_event'


def test_install_steps_retry_once_and_the_publish_step_does_not():
    research = Path('.github/workflows/automation.yml').read_text(encoding='utf-8')
    assert 'for attempt in 1 2; do' in research and 'tesseract-ocr tesseract-ocr-tur && exit 0' in research
    assert research.count('python -m pip install -e . || { sleep 20; python -m pip install -e .; }') == 3
    # CI's two tesseract installs (visual-runtime exited 100 on 13 Dec) retry once too.
    ci = Path('.github/workflows/ci.yml').read_text(encoding='utf-8')
    assert ci.count('for attempt in 1 2; do') == 2
    publish = Path('.github/workflows/publish.yml').read_text(encoding='utf-8')
    assert publish.count('python -m pip install -e . || { sleep 20; python -m pip install -e .; }') == 1
    # The publication command itself is never repeated by the workflow.
    step = publish[publish.index('Publish one due item only after media deployment'):]
    step = step[step.index('run: |'):step.index('- name: Observe')]
    assert '||' not in step and 'for attempt' not in step
    assert publish.count('python -m seferihisar.cli publish --site-url "$SITE_URL" --automatic') == 1
