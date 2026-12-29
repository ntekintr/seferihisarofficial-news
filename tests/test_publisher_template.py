"""28 Dec 2026: Oluşum Haber's logo tag and headline band are cropped off its photograph."""
import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from seferihisar import instagram_source_photos as photos
from seferihisar.publisher_template import TEMPLATES, photograph_rows, without_template
from test_instagram_album_photos import PAPER, album, bound, build, cdn, client, post, slide  # noqa: F401

FOLDER = Path('tests/fixtures/headline-bands')
REAL = ('olusum-template-street.jpg', 'olusum-template-boat.jpg')
RED, SCENE = (133, 5, 8), (90, 140, 170)


def card(size=(1080, 1440), *, tag=RED, label=RED, band='black', scene=SCENE):
    width, height = size
    image = Image.new('RGB', size, scene)
    draw = ImageDraw.Draw(image)
    at = lambda x, y: (round(x * width), round(y * height))
    draw.rectangle(at(0, .78) + (width, height), fill=band)
    draw.rectangle(at(.079, 0) + at(.357, .121), fill=tag)
    draw.rectangle(at(.12, .04) + at(.32, .088), fill='white')     # the logo's letters
    draw.rectangle(at(.079, .72) + at(.357, .778), fill=label)
    draw.rectangle(at(.11, .742) + at(.33, .758), fill='white')    # YEREL HABER
    draw.rectangle(at(.08, .80) + at(.7, .88), fill='#b0b0b0')     # the headline
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=92)
    return out.getvalue()


def opened(data):
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


@pytest.mark.parametrize('name', REAL)
def test_the_real_template_leaves_only_the_photograph(name):
    raw = (FOLDER / name).read_bytes()
    data, cropped = without_template(raw)
    before, after = opened(raw), opened(data)
    assert cropped and after.width == before.width and .55 <= after.height / before.height <= .6
    # The kept rows are the paper's own pixels: a plain crop, nothing redrawn.
    top = round(photograph_rows(before)[0] * before.height)
    same = before.convert('RGB').crop((0, top, before.width, top + after.height))
    assert max(high for _, high in ImageChops.difference(same, after.convert('RGB')).getextrema()) < 48
    # Neither the logo tag (ends at 12.1%) nor the label (starts at 72%) is left.
    assert top >= before.height * .122 and top + after.height <= before.height * .716


@pytest.mark.parametrize('size', [(1080, 1440), (1080, 1350), (576, 768)])
def test_the_template_is_found_at_every_delivered_size(size):
    data, cropped = without_template(card(size))
    image = opened(data)
    assert cropped and image.width == size[0]
    for x, y in ((.2, 0), (.2, 1), (.5, .5)):
        pixel = image.getpixel((round(x * (image.width - 1)), round(y * (image.height - 1))))
        assert max(abs(a - b) for a, b in zip(pixel, SCENE)) < 16


@pytest.mark.parametrize('changes', [{'tag': SCENE}, {'tag': (220, 30, 30)}, {'tag': SCENE, 'size': (1080, 1080)}])
def test_any_other_picture_is_returned_untouched(changes):
    raw = card(**changes)
    assert without_template(raw) == (raw, False)


@pytest.mark.parametrize('changes', [{'label': SCENE}, {'band': 'white'}, {'size': (1080, 1080)}, {'size': (1080, 1920)}])
def test_a_logo_tag_that_cannot_be_cropped_cleanly_is_refused(at, monkeypatch, build, changes):
    raw = card(**changes)
    with pytest.raises(ValueError):
        without_template(raw)
    deliver(monkeypatch, {1: raw})
    _, index, found, _, _ = build(post(at, media_type='IMAGE', media_url=cdn(1)))
    assert index['checks'][0]['status'] == 'download_rejected' and not found


def test_a_breaking_news_text_card_is_untouched():
    raw = card(scene=(190, 0, 20), tag='black', label=(190, 0, 20), band=(190, 0, 20))
    assert without_template(raw) == (raw, False)


def test_an_oversized_template_is_never_left_uncropped():
    image = opened(card((2160, 2880)))
    out = io.BytesIO()
    image.save(out, 'JPEG')
    # 30 Dec 2026: a web original this large is readable now, so an uncropped
    # template of that size must be refused here instead of passing as a photo.
    with pytest.raises(ValueError):
        without_template(out.getvalue())


def test_only_the_permitted_paper_is_cropped():
    sources = json.loads(Path('config/sources.json').read_text(encoding='utf-8'))
    marked = [s for s in sources if s.get('photo_template')]
    assert [s['id'] for s in marked] == ['instagram-olusum-haber']
    assert marked[0]['photo_template'] in TEMPLATES and marked[0]['photo_template_permission']['recorded_on'] == '2026-12-28'
    # The photograph check stays, and so does the credit.
    assert marked[0]['photo_check'] == 'photograph_only' and marked[0]['photo_permission']['credit'] == 'Oluşum Haber'


def deliver(monkeypatch, pictures):
    def get(url, **kwargs):
        response = client().get(url)
        response.iter_content.return_value = [pictures[int(url.split('slide')[1].split('.')[0])]]
        return response
    monkeypatch.setattr('test_instagram_album_photos.client', lambda broken=(): type('Client', (), {'get': staticmethod(get)})())


def test_a_single_template_picture_reaches_the_card_cropped(store, tmp_path, at, monkeypatch, build):
    raw = card()
    deliver(monkeypatch, {1: raw})
    items, index, found, _, _ = build(post(at, media_type='IMAGE', media_url=cdn(1)))
    assert index['checks'][0]['status'] == 'available'
    image = opened(found[items[0]['url']][0][1])
    assert image.width == 768 and 1.2 <= image.width / image.height <= 1.4
    _, _, assigned, check = bound(store, tmp_path, at, monkeypatch, found, items, [None])
    assert list(assigned) == [0] and check.call_count == 1  # The photograph check still decides.


def test_a_source_without_the_permission_keeps_its_whole_picture(at, monkeypatch, build):
    deliver(monkeypatch, {1: card()})
    source = {k: v for k, v in PAPER.items() if not k.startswith('photo_template')}
    items, _, found, _, _ = build(post(at, media_type='IMAGE', media_url=cdn(1)), source=source)
    assert opened(found[items[0]['url']][0][1]).size == (576, 768)


def test_an_albums_clean_slides_come_before_its_cropped_cover(at, monkeypatch, build):
    plain = {}
    for number in (2, 3):
        out = io.BytesIO()
        Image.new('RGB', (1080, 810), (40 * number, 90, 140)).save(out, 'JPEG')
        plain[number] = out.getvalue()
    deliver(monkeypatch, {1: card(), **plain})
    items, index, found, _, _ = build(album(at, slide(1), slide(2), slide(3)))
    order = [slide(n)['id'] for n in (2, 3, 1)]
    assert [p['media_id'] for p in index['photos']] == order
    assert [evidence['media_id'] for evidence, _ in found[items[0]['url']]] == order
