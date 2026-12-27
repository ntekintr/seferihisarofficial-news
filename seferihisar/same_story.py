"""Other sources' reports of one story, read only to find it a real photograph.

Publishers title one story differently, so the comparison rests on words few
current stories share. Calibrated 1 Nov on 213 stories from both cities: of
about 30 pairs at this bar, one was loose. Never merges or changes a record.
"""
import math
import re
from collections import Counter
from datetime import timedelta
from functools import lru_cache

from .domain import normalized, parse_date

WINDOW = timedelta(hours=72)
MIN_SHARED, MIN_TITLE = 7, 3


def stems(text):
    # Turkish suffixes hide a shared word; six letters keep it recognisable.
    value = normalized(text).replace('çevre yolu', 'çevreyolu')
    return {word[:6] for word in re.findall(r'[0-9a-zçğıöşü]{4,}', value)}


def text_of(item):
    return item['title'] + ' ' + (item.get('description') or '')[:500]


def reports(item, items):
    """Same-story news from other sources, the closest first."""
    news = [other for other in items if other.get('kind') == 'news' and other.get('published_at')]
    words = {other['id']: stems(text_of(other)) for other in news}
    counts = Counter(stem for found in words.values() for stem in found)
    rare = max(6, len(news) * .03)
    own, title, stamp = stems(text_of(item)), stems(item['title']), parse_date(item['published_at'])
    found = []
    for other in news:
        if (other['source_id'] == item['source_id']
                or abs(parse_date(other['published_at']) - stamp) > WINDOW):
            continue
        shared = {stem for stem in own & words[other['id']] if counts[stem] <= rare}
        hits = (title & words[other['id']]) | (stems(other['title']) & own)
        if len(shared) >= MIN_SHARED and len(hits) >= MIN_TITLE:
            found.append((len(shared), other))
    return [other for _, other in sorted(found, key=lambda pair: (-pair[0], pair[1]['id']))]


# 24 Dec 2026: an agency story reaches the factory more than once, under
# different headlines (Haberler.com and Sondakika.com print the same DHA text;
# a local site copies it). Holding a card is stricter than borrowing a photo:
# besides the bar above, most of one report's words must recur in the other.
# On 930 Isparta and 392 Seferihisar stories (24 Dec state) no pair at this
# containment was two different events; pairs below it were (several people's
# Regaip Kandili messages, two days of one fair). A local paper's own rewrite
# falls below it; `retold` below weighs the words to find that one.
SAME_REPORT_CONTAINMENT = .75


def same_report(item, other, items):
    """Another source's copy of this very report (different item, same text)."""
    # One source's own two articles are never merged here (a retitled article
    # has its own rule); Haberler.com and Sondakika.com are separate sources.
    if (item.get('kind') != 'news' or other.get('kind') != 'news' or other['id'] == item['id']
            or other.get('source_id') == item.get('source_id')
            or not item.get('published_at') or not other.get('published_at')
            or abs(parse_date(other['published_at']) - parse_date(item['published_at'])) > WINDOW):
        return False
    own, theirs = stems(text_of(item)), stems(text_of(other))
    if not own or not theirs or len(own & theirs) / min(len(own), len(theirs)) < SAME_REPORT_CONTAINMENT:
        return False
    return any(found['id'] == other['id'] for found in reports(item, items))


# 25 Dec 2026: one source's story was out while another source's own wording of
# it was still ready to go out (Seferihisar: SeferihisarLife and İz Gazete on
# one market inspection; Isparta: Demokrat32 and Bomba32 on one equipment
# handover). Containment of every word cannot see a rewrite: most shared words
# are everyday ones. Here each word counts by how rare it is in this factory's
# whole news history, so names, figures and places decide.
#
# Two bars, both measured on every cross-source pair within 72 hours in the
# 25 Dec state (964 Isparta, 405 Seferihisar stories; docs/source-coverage.md
# in Isparta, docs/system-handbook.md in Seferihisar list the outcome):
# - RETOLD: the two texts as a whole, up to two days apart;
# - RETOLD_SHORT: a clipped lead or a social caption against a full text. The
#   whole is then unlike, so both headlines must be covered by the other's
#   text, and the two must be at most half a day apart.
# A phase of an event (a fair "opens" / "opened") and several people's messages
# for one holiday stay apart; so do two quakes, and two dated inspections.
RETOLD_WINDOW, RETOLD_COSINE = timedelta(hours=48), .50
SHORT_WINDOW = timedelta(hours=12)
SHORT_COSINE, SHORT_CONTAINMENT, SHORT_TITLE, SHORT_TITLE_BEST = .15, .40, .45, .60
MIN_WORDS = 8
# Different people greet the same day in the same words. These patterns read
# `normalized` text: "ı" is "i" there and punctuation is a space.
# "Kutlandı" reports a finished event; it is not a greeting.
GREETING = re.compile(r'\bmesaj|\bkutla(?!n)|\bkutlu\b|\btebrik')
OCCASION = re.compile(r'\bkandil|\bbayram|\byeni yil|\byilbaşi|\bhaftasi\b|\bgünü\w*|\büç aylar|\bramazan|\bcumhuriyet')
DATED = re.compile(r'\b(\d{1,2}) (ocak|şubat|mart|nisan|mayis|haziran|temmuz|ağustos|eylül|ekim|kasim|aralik)\b')
MAGNITUDE = re.compile(r'\b(\d \d)(?= (?:mw |ml )?büyüklü)|\bbüyüklü\w* (\d \d)\b')


@lru_cache(maxsize=4096)
def rare_stems(text):
    value = normalized(text).replace('çevre yolu', 'çevreyolu')
    return frozenset(word[:6] for word in re.findall(r'[0-9a-zçğıöşü]{3,}|\d+', value))


def retold_text(item):
    return item['title'] + ' ' + (item.get('description') or '')[:700]


def word_weights(items):
    """How much each word says, from how few of the factory's stories use it."""
    texts = [rare_stems(retold_text(i)) for i in items if i.get('kind') == 'news']
    counts = Counter(stem for found in texts for stem in found)
    return lambda stem: math.log((len(texts) + 1) / max(1, counts[stem]))


def _apart(item, other):
    """Facts that make two look-alike reports two events."""
    texts = [normalized(retold_text(i)) for i in (item, other)]
    if (all(GREETING.search(normalized(i['title'])) for i in (item, other))
            and all(OCCASION.search(t) for t in texts)):
        return True
    for pattern in (DATED, MAGNITUDE):
        own, theirs = ({tuple(filter(None, m)) for m in pattern.findall(t)} for t in texts)
        if own and theirs and not own & theirs:
            return True
    return False


# One newsroom's website and its own Instagram account are two sources here but
# one voice telling one story twice. 26 Dec 2026: SeferihisarLife's 517-homes
# story went out from both within three minutes (cosine .49, one headline
# sharing nothing with the other text). For such a pair one well-covered
# headline and a covered text are enough. Measured on all 41 pairs within 12
# hours in the 26 Dec state: five new pairs, four of them one story (another
# had also gone out twice, 18 Dec); the fifth is a party's holiday message and
# the holiday itself, which the political rule holds anyway.
SISTERS = {'instagram-life': 'seferihisar-life', 'instagram-gundem': 'seferihisar-gundem',
           'instagram-olusum-haber': 'olusum-haber', 'instagram-gazete-yenigun': 'gazete-yenigun',
           'instagram-sehayder': 'sehayder', 'instagram-kulturekoloji': 'kulturekoloji',
           'instagram-seferihisar-mem': 'seferihisar-mem', 'instagram-seferihisar-hastane': 'seferihisar-hastane',
           'instagram-teos': 'teos-kultur-sanat'}
SISTER_CONTAINMENT, SISTER_TITLE = .55, .60


def sisters(item, other):
    own, theirs = item.get('source_id'), other.get('source_id')
    return own != theirs and SISTERS.get(own, own) == SISTERS.get(theirs, theirs)


def retold(item, other, weight):
    """Another source's own wording of this story; `weight` is `word_weights`."""
    if (item.get('kind') != 'news' or other.get('kind') != 'news' or other['id'] == item['id']
            or other.get('source_id') == item.get('source_id')
            or not item.get('published_at') or not other.get('published_at')):
        return False
    gap = abs(parse_date(other['published_at']) - parse_date(item['published_at']))
    if gap > RETOLD_WINDOW:
        return False
    own, theirs = rare_stems(retold_text(item)), rare_stems(retold_text(other))
    shared = own & theirs
    if len(shared) < MIN_WORDS:
        return False
    total = lambda words, power=1: sum(weight(w) ** power for w in words)
    norm = math.sqrt(total(own, 2) * total(theirs, 2))
    cosine = total(shared, 2) / norm if norm else 0
    if cosine >= RETOLD_COSINE:
        return not _apart(item, other)
    if gap > SHORT_WINDOW or cosine < SHORT_COSINE:
        return False
    least = min(total(own), total(theirs))
    contained = total(shared) / least if least else 0
    if contained < SHORT_CONTAINMENT:
        return False
    told = []
    for title, text in ((rare_stems(item['title']), theirs), (rare_stems(other['title']), own)):
        whole = total(title)
        told.append(total(title & text) / whole if whole else 0)
    if sisters(item, other) and contained >= SISTER_CONTAINMENT and max(told) >= SISTER_TITLE:
        return not _apart(item, other)
    return min(told) >= SHORT_TITLE and max(told) >= SHORT_TITLE_BEST and not _apart(item, other)
