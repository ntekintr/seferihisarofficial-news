"""13 Dec 2026: the photo-free card (editorial-cream-v4) centres its label,
heading and summary, grows a short summary and centres the label in its pill.
Cards with a picture and claimed v3 cards keep their exact bytes."""
import pytest
from PIL import Image

from seferihisar import render
from seferihisar.card_layout import FILLED_HERO, SUPPORTED, VERSION, centered_text, filled_hero
from seferihisar.editorial_render import CENTERED_SUMMARY, IVORY, TextFields, editorial_card
from seferihisar.render import render_post

TITLE = 'İzmir barajlarında kritik eşik! Üç baraj yüzde 40’ın altında kaldı'
SUMMARY = ('İzmir’de barajların doluluk oranlarına ilişkin 11 Aralık verileri açıklandı. Beş barajın su '
           'seviyeleri arasındaki fark dikkat çekerken Ürkmez ve Alaçatı Kutlu Aktaş yüzde 50’nin üzerinde kaldı.')


def spy(monkeypatch):
    seen = []
    original = TextFields.line

    def line(self, value, x, y, size, color, role, box, bold=False):
        seen.append((role, y, size))
        return original(self, value, x, y, size, color, role, box, bold)
    monkeypatch.setattr(TextFields, 'line', line)
    return seen


def ivory_rows(path, top, bottom):
    image = Image.open(path).convert('RGB')
    ivory = Image.new('RGB', (1, 1), IVORY).getpixel((0, 0))
    rows = [y for y in range(top, bottom)
            if any(sum(abs(a - b) for a, b in zip(image.getpixel((x, y)), ivory)) > 60 for x in range(80, 1000, 2))]
    return rows[0] - top, bottom - rows[-1] - 1


@pytest.mark.parametrize('story', [False, True])
def test_photo_free_card_is_centred_between_header_and_footer(tmp_path, story):
    path = tmp_path / 'card.jpg'
    editorial_card(TITLE, SUMMARY, 'news', path, story=story, caption_note=True, centered=True)
    top = (404 if story else 144) + 20 + 8
    bottom = (1530 if story else 1190) - 8 - 3
    above, below = ivory_rows(path, top, bottom)
    assert abs(above - below) <= 4
    # The v3 card left the lower half empty.
    editorial_card(TITLE, SUMMARY, 'news', tmp_path / 'old.jpg', story=story, caption_note=True)
    above, below = ivory_rows(tmp_path / 'old.jpg', top, bottom)
    assert below > 3 * above


def test_short_summary_grows_and_a_long_one_keeps_size_and_ellipsis(tmp_path, monkeypatch):
    seen = spy(monkeypatch)
    editorial_card(TITLE, SUMMARY, 'news', tmp_path / 'a.jpg', centered=True)
    assert {size for role, _, size in seen if role == 'summary'} == {CENTERED_SUMMARY[0]}
    seen.clear()
    editorial_card('Kısa başlık', 'Uzun özet metni kartın alanını aşacak kadar sürer. ' * 12, 'news',
                   tmp_path / 'b.jpg', centered=True)
    assert {size for role, _, size in seen if role == 'summary'} == {30}


def test_summary_lines_keep_an_even_rhythm(tmp_path, monkeypatch):
    # "İzmir…" and "Ürkmez…" lines no longer sit higher than their neighbours.
    seen = spy(monkeypatch)
    editorial_card(TITLE, SUMMARY, 'news', tmp_path / 'a.jpg', centered=True)
    tops = [y for role, y, _ in seen if role == 'summary']
    assert len(tops) >= 4 and len({b - a for a, b in zip(tops, tops[1:])}) == 1


def test_label_capitals_are_centred_in_the_pill(tmp_path):
    for label_category, name in (('news', 'a.jpg'), ('outage', 'b.jpg')):
        path = tmp_path / name
        editorial_card('Seferihisar’da planlı elektrik kesintisi', 'Ayrıntılar açıklandı.', label_category,
                       path, centered=True)
        image = Image.open(path).convert('RGB')
        pill = [y for y in range(170, 1180) if image.getpixel((86, y))[0] > 220 and image.getpixel((86, y))[2] < 90]
        top, bottom = pill[0], pill[-1]
        # Ink of an H-height capital column (E of YEREL / L of ELEKTRİK) inside the pill.
        ink = [y for y in range(top, bottom + 1)
               if any(sum(image.getpixel((x, y))) < 200 for x in range(98, 140))]
        assert abs((ink[0] - top) - (bottom - ink[-1])) <= 2


def test_cards_with_a_picture_keep_their_exact_bytes(tmp_path):
    photo = tmp_path / 'photo.jpg'
    Image.new('RGB', (1080, 600), '#335577').save(photo)
    for story in (False, True):
        editorial_card(TITLE, SUMMARY, 'news', tmp_path / 'v3.jpg', story=story, illustration=photo,
                       caption_note=True, fill_hero=True)
        editorial_card(TITLE, SUMMARY, 'news', tmp_path / 'v4.jpg', story=story, illustration=photo,
                       caption_note=True, fill_hero=True, centered=True)
        assert (tmp_path / 'v3.jpg').read_bytes() == (tmp_path / 'v4.jpg').read_bytes()


def test_claimed_v3_cards_keep_their_layout_and_new_cards_use_v4():
    assert FILLED_HERO in SUPPORTED and VERSION == 'editorial-cream-v4' and VERSION in SUPPORTED
    assert centered_text({'status': 'prepared'}) and centered_text({'status': 'published', 'card_layout': VERSION})
    assert not centered_text({'status': 'published', 'card_layout': FILLED_HERO})
    assert not centered_text({'status': 'published'})
    # The picture still fills the spare band on both versions.
    assert filled_hero({'status': 'published', 'card_layout': FILLED_HERO})
    assert filled_hero({'status': 'published', 'card_layout': VERSION})


@pytest.mark.parametrize('layout,expected', [(FILLED_HERO, False), (VERSION, True)])
def test_render_post_passes_the_version_to_the_card(tmp_path, monkeypatch, layout, expected):
    calls = []
    monkeypatch.setattr(render, 'card', lambda *args, **kwargs: calls.append(kwargs['centered']))
    post = {'id': 'c' * 24, 'kind': 'news', 'status': 'published', 'category': 'news', 'card_layout': layout,
            'title': 'Kısa', 'slides': [{'title': 'Kısa başlık', 'body': 'Kısa özet metni burada duruyor.'}]}
    render_post(post, tmp_path)
    assert calls and set(calls) == {expected}
