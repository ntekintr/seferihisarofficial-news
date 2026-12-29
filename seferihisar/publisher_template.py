"""Crop a permitted paper's own photograph out of its fixed Instagram template.

Owner's decision, 28 Dec 2026: Oluşum Haber's pictures may be cropped straight and
used with credit. Its template never changes: a red logo tag hangs from the top
edge, a red section label stands on a black headline band at the bottom, and the
photograph fills the frame between them.

Only the rows between the tag and the label are kept, at full width. Nothing is
erased, covered or redrawn. A picture without the logo tag is returned unchanged;
one that carries the tag but cannot be cropped cleanly is refused, because the
photograph check alone let a real template through (28 Dec 2026, CI). That check
still decides about whatever is left.
"""
import io

from PIL import Image

TEMPLATES = ('red-tag-black-band',)
SCAN = (300, 400)          # a small copy is enough to find flat areas
TAG = (.12, .32)           # columns inside the logo tag
LABEL = (.09, .345)        # columns inside the section label
MIN_KEEP = .45


def _red(pixel):
    red, green, blue = pixel
    return 95 <= red <= 175 and green < 50 and blue < 50


def _dark(pixel):
    return max(pixel) < 40


def _share(pixels, row, columns, test):
    first, last = (round(edge * SCAN[0]) for edge in columns)
    return sum(test(pixels[x, row]) for x in range(first, last)) / (last - first)


def scan(image):
    return image.convert('RGB').resize(SCAN, Image.Resampling.BOX).load()


def tagged(pixels):
    """The logo tag's plain red margin opens the frame."""
    return all(_share(pixels, row, TAG, _red) >= .9 for row in range(2, 6))


def photograph_rows(image):
    """(first, last) row of the photograph as shares of the height, or None."""
    pixels, height = scan(image), SCAN[1]
    if not .7 <= image.width / image.height <= .82 or not tagged(pixels):
        return None
    # The tag's last plain row ends it.
    tag = [row for row in range(round(height * .05), round(height * .18)) if _share(pixels, row, TAG, _red) >= .9]
    label = [row for row in range(round(height * .6), round(height * .82))
             if all(_share(pixels, row + n, LABEL, _red) >= .9 for n in range(3))]
    if not tag or not label:
        return None
    # The black headline band closes the frame under the label.
    if not all(_share(pixels, row, (.1, .9), _dark) >= .9 for row in range(height - 10, height - 2)):
        return None
    # An anniversary mark rises slightly above the label on the right.
    top, bottom = (tag[-1] + 4) / height, (label[0] - 6) / height
    return (top, bottom) if bottom - top >= MIN_KEEP else None


def without_template(raw):
    """(bytes, cropped?) of a downloaded picture. The caller's own checks follow."""
    with Image.open(io.BytesIO(raw)) as image:
        # Whatever the photograph cleaning refuses anyway is left for it to refuse.
        if image.width * image.height > 4_000_000:
            raise ValueError('Oversized picture of a templated paper')
        if (image.format not in ('JPEG', 'PNG', 'WEBP')
                or getattr(image, 'n_frames', 1) != 1 or image.getexif().get(274, 1) not in (0, 1)):
            return raw, False
        rows = photograph_rows(image)
        if rows is None:
            if tagged(scan(image)):
                raise ValueError('Lettered template cannot be cropped')
            return raw, False
        target = io.BytesIO()
        image.convert('RGB').crop((0, round(rows[0] * image.height), image.width, round(rows[1] * image.height))).save(
            target, format='JPEG', quality=93)
    return target.getvalue(), True
