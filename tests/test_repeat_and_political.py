"""26 Dec 2026: one story went out twice within three minutes, with one photograph,
under a wrong EĞİTİM label, and it was a political speech.

Owner, asked for a change that stops the repeat and puts political speeches to
them first: "Evet, hazırla".
"""
import json
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest

from seferihisar import political
from seferihisar.domain import parse_date
from seferihisar.editor import editorial_category
from seferihisar.operations import summary
from seferihisar.publication_policy import duplicate_reason, same_photograph_claimed
from seferihisar.quality import news_editorial_reason
from seferihisar.same_story import SISTERS, retold, sisters, word_weights
from seferihisar.schedule import prepare
from seferihisar.store import Store

AT = parse_date('2026-12-26T18:45:00+03:00')
SITE = 'https://seferihisarlife.com/517-konut/'
POST = 'https://www.instagram.com/p/Dhan0EYIHNW/'


def news(sid='seferihisar-life', title='Seferihisar’da yeni park açıldı',
         text='Seferihisar Belediyesi yeni parkı ilçe sakinlerinin kullanımına açtı ve bakım çalışmalarını tamamladı.',
         url=SITE, minutes=50, category='news'):
    return {'kind': 'news', 'title': title, 'description': text, 'url': url, 'identity': url, 'sources': [url],
            'source_id': sid, 'source_name': sid, 'category': category,
            'published_at': (AT - timedelta(minutes=minutes)).isoformat()}


ARTICLE = news(title='Cumhurbaşkanı Erdoğan Seferihisar’da 517 konutun teslim edildiğini açıkladı', category='education',
               text='Cumhurbaşkanı Recep Tayyip Erdoğan, İzmir Eğitim Yatırımları Toplu Açılış Töreni\'nde yaptığı konuşmada '
                    'Seferihisar\'daki yatırımlara da değindi. Erdoğan, bu yıl içinde Seferihisar\'da 517 konutun anahtarlarının '
                    'hak sahiplerine teslim edildiğini bildirirken, ilçede yürütülen millet bahçesi projesi ile İzmir genelinde '
                    'başlatılan "Yarısı Bizden" kampanyasının detaylarını paylaştı.')
CAPTION = news('instagram-life', 'Seferihisar\'a konut ve yeşil alan müjdeleri', url=POST, minutes=42, category='education',
               text='Seferihisar\'a konut ve yeşil alan müjdeleri! Cumhurbaşkanı Recep Tayyip Erdoğan, İzmir Eğitim Yatırımları '
                    'Toplu Açılış Töreni\'nde ilçemize yönelik önemli bilgileri paylaştı. Seferihisar\'da bu yıl 517 konutun '
                    'anahtarları hak sahiplerine teslim edildi. Konak\'tan Bergama\'ya millet bahçesi projeleri sürüyor. '
                    'İzmir\'de "Yarısı Bizden" kentsel dönüşüm kampanyası başlıyor!')


@pytest.fixture
def store(tmp_path):
    with closing(Store(tmp_path / 'state.sqlite')) as opened:
        yield opened


# --- one newsroom, two channels ---------------------------------------------

def history():
    fillers = [news('haberler', f'Seferihisar haber {n}', f'Seferihisar ilçesinde {n} numaralı ayrı çalışma tamamlandı.',
                    f'https://www.haberler.com/{n}/') for n in range(40)]
    return [{**row, 'id': str(n)} for n, row in enumerate([ARTICLE, CAPTION, *fillers])]


def test_a_newsrooms_site_and_its_own_instagram_tell_one_story():
    rows = history()
    weight = word_weights(rows)
    assert sisters(ARTICLE, CAPTION) and retold(rows[0], rows[1], weight) and retold(rows[1], rows[0], weight)


def test_the_wider_bar_is_only_for_sisters_and_only_for_half_a_day(monkeypatch):
    # The general bar is out of reach here, so only the sisters' bar is measured.
    monkeypatch.setattr('seferihisar.same_story.RETOLD_COSINE', 2)
    monkeypatch.setattr('seferihisar.same_story.SHORT_TITLE', 2)
    rows = history()
    assert retold(rows[0], rows[1], word_weights(rows))
    weight = word_weights(rows)
    stranger = {**rows[1], 'source_id': 'instagram-sehayder'}
    later = {**rows[1], 'published_at': (AT + timedelta(hours=13)).isoformat()}
    assert not retold(rows[0], stranger, weight) and not retold(rows[0], later, weight)
    other = {**rows[1], 'title': 'Sığacık’ta balıkçılar yeni sezona hazırlanıyor',
             'description': 'Sığacık balıkçı barınağında ağlar onarıldı, tekneler bakıma alındı ve yeni sezon hazırlığı sürüyor.'}
    assert not retold(rows[0], other, weight)


def test_every_sister_pair_names_two_configured_sources():
    ids = {s['id'] for s in json.loads(Path('config/sources.json').read_text(encoding='utf-8'))}
    assert set(SISTERS) | set(SISTERS.values()) <= ids
    assert not sisters({'source_id': 'dha'}, {'source_id': 'haberler'}) and not sisters(ARTICLE, ARTICLE)


# --- one photograph, one card -----------------------------------------------

def card(store, item, photo, status, number):
    key, _ = store.upsert(item, AT.isoformat())
    post = {'id': str(number) * 24, 'item_id': key, 'revision': 1, 'kind': 'news', 'due_at': AT.isoformat(),
            'title': item['title'], 'slides': [{'title': item['title'], 'body': item['description']}],
            'source_photo_keys': {'0': photo} if photo else {}}
    with store.db:
        store.db.execute('INSERT INTO posts(id,item_id,revision,kind,due_at,status,payload) VALUES (?,?,?,?,?,?,?)',
                         (post['id'], key, 1, 'news', AT.isoformat(), status, json.dumps(post)))
    return next(p for p in store.posts() if p['id'] == post['id'])


def picture(store, key, sha, url, table='source_photos'):
    payload = json.dumps({'sha256': sha, 'image_url': url})
    with store.db:
        if table == 'source_photos':
            store.db.execute('INSERT INTO source_photos VALUES (?,?,?,?,?)', (key, key, 1, payload, b'x'))
        else:
            store.db.execute('INSERT INTO source_photo_uses VALUES (?,?,?,?)', (key, key, 1, payload))


PARK = news(url='https://seferihisarlife.com/park/')
ROAD = news('haberler', 'Seferihisar’da yol çalışması başladı', 'Karayolları ekipleri kavşakta asfalt yenileme işine girişti.',
            'https://www.haberler.com/yol/')


@pytest.mark.parametrize('table', ['source_photos', 'source_photo_uses'])
@pytest.mark.parametrize('status', ['published', 'publishing', 'uncertain'])
def test_a_photograph_already_out_stops_the_next_story_that_carries_it(store, table, status):
    picture(store, 'a' * 24, 'aa:bb', 'https://seferihisarlife.com/2.webp', table)
    picture(store, 'b' * 24, 'aa:bb', 'https://seferihisarlife.com/2-kopya.webp')
    card(store, PARK, 'a' * 24, status, 1)
    second = card(store, ROAD, 'b' * 24, 'prepared', 2)
    assert duplicate_reason(store, second) == 'duplicate_story'


def test_drafts_may_share_a_photograph_and_other_pictures_never_stop_a_card(store):
    picture(store, 'a' * 24, 'aa:bb', 'https://seferihisarlife.com/2.webp')
    picture(store, 'b' * 24, 'cc:dd', 'https://foto.haberler.com/yol.jpg')
    card(store, PARK, 'a' * 24, 'prepared', 1)
    assert not same_photograph_claimed(store, card(store, ROAD, 'a' * 24, 'prepared', 2))
    with store.db:
        store.db.execute("UPDATE posts SET status='published' WHERE id=?", ('1' * 24,))
    third = card(store, news('dha', 'Seferihisar’da hasat başladı', url='https://www.dha.com.tr/h/'), 'b' * 24, 'prepared', 3)
    assert not same_photograph_claimed(store, third)
    assert not same_photograph_claimed(store, {**third, 'source_photo_keys': {}})


# --- the declined weekly class under a new name ------------------------------

@pytest.mark.parametrize('title,held', [('Canan Altan ile Hatha Yoga', True), ('CANAN ALTAN İLE HATHA YOGA', True),
                                        ('Canan Tutal İle Hatha Yoga', True), ('Ayşe Kaya ile Hatha Yoga', False),
                                        ('Canan Altan ile Seramik', False)])
def test_the_declined_weekly_yoga_class_does_not_return_under_a_new_surname(title, held):
    from seferihisar.publication_policy import owner_exclusion
    assert (owner_exclusion({'kind': 'event', 'title': title}) == 'owner_excluded') is held


# --- politics is asked first ------------------------------------------------

@pytest.mark.parametrize('text', [
    'Cumhurbaşkanı ilçedeki yatırımları anlattı.', 'Recep Tayyip Erdoğan açılışta konuştu.',
    'Milletvekili Ayşe Kaya esnafı gezdi.', 'Çevre Bakanı Murat Kurum ilçeye geldi.', 'Genel Başkan Yardımcısı üreticileri dinledi.',
    'Yeni Parti Seferihisar örgütü toplandı.', 'YENİ Partili gençler buluştu.', 'Bakan Yardımcısı okulu inceledi.'])
def test_a_political_story_waits_for_the_owner(text):
    item = news(text=text + ' Seferihisar ziyaretinde ilçe sakinleriyle görüşüldü.')
    assert political.reason(item) == news_editorial_reason(item) == 'political_review_required'


@pytest.mark.parametrize('text', [
    'Cumhurbaşkanlığı Kupası yelken yarışları Sığacık’ta yapıldı.', 'Ahmet Erdoğan zeytin hasadına başladı.',
    'Belediye Başkan Vekili Fuat Gümüş parkı inceledi.', 'Denize bakan sahil yolu yenilendi.',
    'Millî Eğitim Bakanlığı takvimi açıkladı.', 'İki parsel için imar planı askıya çıktı.'])
def test_ordinary_local_news_is_not_political(text):
    assert political.reason(news(text=text)) is None


def test_a_held_story_is_kept_and_named_on_the_panel_without_a_card(store):
    store.upsert(ARTICLE, AT.isoformat())
    store.upsert(PARK, AT.isoformat())
    prepare(store, AT)
    assert [p['title'] for p in store.posts()] == ['Yerel Haberler: ' + PARK['title']]
    result = summary(store, AT)
    assert result['editorial_holds']['political_review_required'] == 1
    assert [row['url'] for row in result['political_review']] == [SITE]
    assert summary(store, AT + timedelta(hours=49))['political_review'] == []


@pytest.mark.parametrize('status,asked', [('published', set()), ('uncertain', set()), ('blocked_source', {SITE, POST})])
def test_the_owner_is_not_asked_about_a_report_that_already_went_out(store, status, asked):
    """30 Dec 2026 (Isparta): "yayınlansın mı?" was asked of a report published two days before."""
    other = news('dha', 'Milletvekili Kaya Sığacık esnafını gezdi', 'Milletvekili Ayşe Kaya, Sığacık’taki esnafı dinledi ve '
                 'balıkçı barınağındaki çalışmaları yerinde inceledi.', 'https://www.dha.com.tr/sigacik/')
    card(store, ARTICLE, None, status, 1)
    for item in (CAPTION, other, *({k: v for k, v in row.items() if k != 'id'} for row in history()[2:])):
        store.upsert(item, AT.isoformat())
    result = summary(store, AT)
    assert {row['url'] for row in result['political_review']} == asked | {other['url']}
    # The hold itself is unchanged: all three are still kept from publication.
    assert result['editorial_holds'][political.REASON] == 3


def test_only_the_owners_recorded_words_release_exactly_that_story(tmp_path):
    path = tmp_path / 'approvals.json'
    row = {'url': SITE, 'owner_statement': 'Evet, paylaş', 'recorded_on': '2026-12-26'}
    path.write_text(json.dumps([row]), encoding='utf-8')
    assert political.reason(ARTICLE, path) is None and political.reason(CAPTION, path) == political.REASON


@pytest.mark.parametrize('content', ['', '{}', '[{"url": "%s"}]' % SITE, 'null',
                                     json.dumps([{'url': SITE, 'owner_statement': ' ', 'recorded_on': '2026-12-26'}])])
def test_a_damaged_or_wordless_approval_releases_nothing(tmp_path, content):
    path = tmp_path / 'approvals.json'
    path.write_text(content, encoding='utf-8')
    assert political.reason(ARTICLE, path) == political.REASON
    assert political.reason(ARTICLE, tmp_path / 'yok.json') == political.REASON


def test_the_recorded_approvals_are_well_formed():
    for row in json.loads(political.APPROVALS.read_text(encoding='utf-8')):
        assert set(row) == {'url', 'owner_statement', 'recorded_on'} and row['owner_statement'].strip()


# --- EĞİTİM means education -------------------------------------------------

def test_a_ceremonys_name_does_not_make_a_housing_story_education():
    assert editorial_category(ARTICLE) == editorial_category(CAPTION) == 'news'


@pytest.mark.parametrize('title,text', [
    ('Halk Eğitimi Merkezi yeni kurslar açıyor', 'Seferihisar’da kayıtlar sürüyor.'),
    ('Seferihisarlı öğrencilere ödül', 'Seferihisar’daki eğitim yılı törenle kapandı.'),
    ('Seferihisar’da bilinçli nesiller', 'Enerji konulu eğitim verildi, ardından seminer düzenlendi.')])
def test_real_education_news_keeps_its_label(title, text):
    assert editorial_category(news(title=title, text=text, category='education')) == 'education'


def test_an_education_event_is_unchanged():
    assert editorial_category({**news(category='education'), 'kind': 'event'}) == 'education'
