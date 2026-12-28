"""28 Dec 2026: a publisher's own tip line is its signature, not a private contact."""
import pytest

from seferihisar.editor import caption, headline
from seferihisar.quality import news_editorial_reason
from seferihisar.text_quality import source_body

# Fictional number; the layout is the one of the held captions of 26 and 27 Dec 2026.
FOOTER = ('\n\n📺 Yedek hesabımızı takip ediniz; olusumhaberr\n\n☎️ Whatsapp ihbar hattımız; 0532 123 45 67'
          '\n\n🌐 Web Sitemizi ziyaret ediniz; www.olusumhaber.com.tr')
BODY = ('Seferihisar’da mahalle sakinleri, 18. Sokak’taki yolların bozuk ve çamur içinde olmasına tepki gösterdi. '
        'Vatandaşlar sokağın bir an önce onarılmasını istedi.')


def item(description=BODY + FOOTER, source_id='instagram-olusum-haber', title='Seferihisar’da çamurlu sokağa tepki var'):
    url = 'https://www.instagram.com/p/EXAMPLE1/'
    return {'kind': 'news', 'category': 'news', 'source_id': source_id, 'source_name': 'Oluşum Haber Instagram',
            'title': title, 'description': description, 'url': url, 'sources': [url],
            'published_at': '2026-12-26T17:19:00+03:00'}


def test_the_publishers_signature_neither_holds_the_story_nor_reaches_the_card():
    value = item()
    assert news_editorial_reason(value) is None
    assert source_body(value) == BODY
    text = caption(value, headline(value, 'news'))
    for part in ('0532', 'ihbar hattımız', 'Yedek hesab', 'olusumhaber.com'):
        assert part not in text


@pytest.mark.parametrize('description', [
    BODY + ' Yardım için 0533 765 43 21.' + FOOTER,
    BODY + FOOTER + '\nSahiplenmek için 0533 765 43 21',
    BODY + '\n☎️ Whatsapp ihbar hattımız; 0532 123 45 67 Ayşe Hanım',
    '☎️ Whatsapp ihbar hattımız; 0532 123 45 67\n' + BODY,
])
def test_any_other_number_in_the_same_source_still_holds_the_story(description):
    assert news_editorial_reason(item(description)) == 'personal_mobile_number'


def test_a_number_in_the_heading_still_holds_the_story():
    assert news_editorial_reason(item(title='Seferihisar’da kayıp kedi için 0533 765 43 21')) == 'personal_mobile_number'


@pytest.mark.parametrize('source_id', ['instagram-sehayder', 'olusum-haber', 'example-haber'])
def test_the_same_lines_from_any_other_source_still_hold_the_story(source_id):
    from seferihisar.text_quality import without_publisher_footer
    value = item(source_id=source_id)
    assert without_publisher_footer(value) == value['description']
    assert news_editorial_reason(value) == 'personal_mobile_number'