"""Owner content rules: power cuts and theatre only in Seferihisar, theatre
only as a story, no surveys.

22 Nov 2026: "Seferihisar için planlı elektrik kesintileri sadece Seferihisar
için olanlar paylaşılsın urla Güzelbahçe vs olmasın. Tiyatro Seferihisar da
varsa paylaşılsın başka ilçe tiyatroları vs paylaşılmasın."

1 Dec 2026: "Anketleri ve tiyatroları gönderi olarak paylaşma." Surveys are
not published anywhere.

2 Dec 2026, on theatre: "Tiyatro içerikleri de gönderi olarak yayınlanmasın.
Sadece story olarak yayınlansın." A Seferihisar stage show gets story-only
cards (`STORY_ONLY`), like a power cut; it never takes a feed post and never
appears in a feed digest. Another district's theatre stays unpublished.

14 Dec 2026: "Sadece Seferihisar". Nearby İzmir news, announcements and
events (Urla, Güzelbahçe, Özdere…) are no longer published either; see
`_place_reason`. Official weather and AFAD notices keep their own rules.
An unclear place is not published (safe side).
Standard library only: the state writer may import this module.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .domain import PLACES, normalized

# Seferihisar district: TÜİK neighbourhood list (citypopulation.de, 2022) plus
# the Ürkmez/Doğanbey settlements, Akarca (GDZ, Wikipedia) and the Teos site.
# Only names that are distinctive are evidence; Atatürk, Cumhuriyet, Tepecik,
# Turgut, Düzce, Payamlı (also a Güzelbahçe neighbourhood in GDZ) or Beyler
# are common elsewhere and prove nothing on their own.
EVIDENCE = ('seferihisar', 'sığacık', 'sigacik', 'ürkmez', 'urkmez', 'doğanbey', 'doganbey',
            'teos', 'gödence', 'godence', 'ulamış', 'ulamis', 'bengiler', 'kavakdere',
            'orhanlı', 'orhanli', 'mersin alanı', 'mersinalanı', 'çolak ibrahim bey', 'çolakibrahimbey')
# Seferihisar names that contain another place's name.
OWN_COMPOUNDS = ('mersin alanı', 'mersinalanı')
IZMIR_DISTRICTS = ('aliağa', 'balçova', 'bayındır', 'bayraklı', 'bergama', 'beydağ', 'bornova',
                   'buca', 'çeşme', 'çiğli', 'dikili', 'foça', 'gaziemir', 'güzelbahçe', 'karabağlar',
                   'karaburun', 'karşıyaka', 'kemalpaşa', 'kınık', 'kiraz', 'konak', 'menderes',
                   'menemen', 'narlıdere', 'ödemiş', 'selçuk', 'tire', 'torbalı', 'urla')
NEARBY_LOCALITIES = ('guzelbahce', 'özdere', 'ozdere', 'gümüldür', 'gumuldur', 'yelki', 'bademler',
                     'çamlıçay', 'kuşçular', 'zeytineli', 'balıklıova', 'gülbahçe', 'kuşadası')
# Other provinces (touring shows); İzmir itself and Düzce (also a Seferihisar
# neighbourhood) are left out.
PROVINCES = ('adana', 'adıyaman', 'afyon', 'afyonkarahisar', 'ağrı', 'aksaray', 'amasya', 'ankara',
             'antalya', 'ardahan', 'artvin', 'aydın', 'balıkesir', 'bartın', 'batman', 'bayburt',
             'bilecik', 'bingöl', 'bitlis', 'bolu', 'burdur', 'bursa', 'çanakkale', 'çankırı', 'çorum',
             'denizli', 'diyarbakır', 'edirne', 'elazığ', 'erzincan', 'erzurum', 'eskişehir',
             'gaziantep', 'giresun', 'gümüşhane', 'hakkari', 'hatay', 'ığdır', 'isparta', 'istanbul',
             'kahramanmaraş', 'karabük', 'karaman', 'kars', 'kastamonu', 'kayseri', 'kırıkkale',
             'kırklareli', 'kırşehir', 'kilis', 'kocaeli', 'konya', 'kütahya', 'malatya', 'manisa',
             'mardin', 'mersin', 'muğla', 'muş', 'nevşehir', 'niğde', 'ordu', 'osmaniye', 'rize',
             'sakarya', 'samsun', 'siirt', 'sinop', 'sivas', 'şanlıurfa', 'şırnak', 'tekirdağ', 'tokat',
             'trabzon', 'tunceli', 'uşak', 'van', 'yalova', 'yozgat', 'zonguldak', 'kıbrıs', 'lefkoşa')
FOREIGN = IZMIR_DISTRICTS + NEARBY_LOCALITIES + PROVINCES
# A street or a person named after a place is not that place.
STREET = r'(?:cad\w*|cd|bulvar\w*|blv\w*|bul|sok\w*|sk|yolu)\b'

OUTAGE_NOTICE = re.compile(r'kesinti|kesilece|kesilme|enerji verilemeyece|elektriksiz')
THEATRE_TEXT = re.compile(r'\btiyatro\w*|\bmüzikal\w*|\bçocuk oyunu\b|\bsahne oyunu\b|\bstand ?up\b')
# A place called a theatre is not a play: a concert at Teos Antik Tiyatrosu or
# a festival in the Ürkmez Tiyatro Salonu stays. Matched on `normalized` text.
THEATRE_VENUE = re.compile(r'\bantik tiyatro\w*|\btiyatro salon\w*|\ba[cç]ik ?hava tiyatro\w*|\bamfi ?tiyatro\w*')
SURVEY_TEXT = re.compile(r'\banket\w*|\bkamuoyu ara[sş]tirma\w*|\bmemnuniyet ara[sş]tirma\w*')

REASONS = ('outage_outside_district', 'outage_mixed_districts',
           'theatre_outside_district', 'theatre_location_unconfirmed',
           'theatre_story_only', 'survey_excluded', 'news_outside_district',
           'event_outside_district', 'firm_promotion')
# The `formats` of a card that goes out as a story and never as a feed post.
STORY_ONLY = ('story',)


def _words(values):
    return tuple(normalized(v) for v in values)


_EVIDENCE, _OWN, _FOREIGN = _words(EVIDENCE), _words(OWN_COMPOUNDS), _words(FOREIGN)
_PROVINCES = _words(PROVINCES)
_PLACES = _words(PLACES)
SERVICE_CATEGORIES = ('weather',)
SERVICE_SOURCES = ('mgm', 'afad')


def _has(value, names):
    return any(re.search(r'\b' + re.escape(name) + r'\b', value) for name in names)


def seferihisar(text: str) -> bool:
    return _has(normalized(text or ''), _EVIDENCE)


def foreign(text: str, names=None) -> bool:
    value = normalized(text or '')
    for own in _OWN:
        value = re.sub(r'\b' + re.escape(own) + r'\b', ' ', value)
    for name in (_FOREIGN if names is None else names):
        for match in re.finditer(r'\b' + re.escape(name) + r'\b', value):
            before, after = value[:match.start()].split()[-1:], value[match.end():]
            if before == ['adnan'] or re.match(r'\s+' + STREET, after):
                continue
            return True
    return False


def _text(item):
    return normalized((item.get('title') or '') + ' ' + (item.get('description') or ''))


def theatre_like(item: dict) -> bool:
    text = _text(item)
    stage = bool(THEATRE_TEXT.search(THEATRE_VENUE.sub(' ', text)))
    if item.get('category') == 'theatre':
        # The category came from "tiyatro" in a venue name only.
        return stage or not THEATRE_VENUE.search(text)
    if item.get('kind') != 'event':
        return False
    # Biletinial files every stage show (plays, children's plays, stand-up)
    # under its /tiyatro/ section, whatever the factory's category says.
    for key in ('url', 'ticket_url'):
        value = item.get(key)
        if isinstance(value, str) and '/tiyatro/' in urlsplit(value).path.casefold():
            return True
    return stage


def survey_like(item: dict) -> bool:
    return bool(SURVEY_TEXT.search(_text(item)))


def outage_notice(item: dict) -> bool:
    return item.get('category') == 'outage' and (
        item.get('kind') == 'event'
        or bool(OUTAGE_NOTICE.search(normalized(item.get('title', '') + ' ' + item.get('description', '')))))


def _outage_reason(item):
    if item.get('kind') == 'event':
        location = item.get('location') or ''
        place = location.split(' · ', 1)[0]
        # GDZ records name their district first: "Urla · Altıntaş, Yaka".
        if ' · ' in location and normalized(place) == 'seferihisar':
            return None
        text = item.get('title', '') + '\n' + location
        if foreign(text) or not seferihisar(text):
            return 'outage_outside_district'
        return None
    title, lines = item.get('title', ''), (item.get('description') or '').splitlines()
    if not seferihisar(title) and not any(seferihisar(line) for line in lines):
        return 'outage_outside_district'
    if foreign(title) or any(foreign(line) for line in lines):
        return 'outage_mixed_districts'
    return None


def _theatre_reason(item):
    if item.get('kind') == 'event':
        # The venue decides; a district named in the play's blurb does not.
        text = item.get('location') or ''
    else:
        # News: a Seferihisar headline decides; otherwise the whole text.
        title = item.get('title', '')
        if seferihisar(title) and not foreign(title):
            return None
        text = title + '\n' + (item.get('description') or '')
    if foreign(text):
        return 'theatre_outside_district'
    if not seferihisar(text):
        return 'theatre_location_unconfirmed'
    return None


def evidence(text: str) -> bool:
    """Seferihisar named as a place: `EVIDENCE` or `domain.PLACES` (Akarca, …).

    A street or road named after Seferihisar ("Seferihisar Caddesi", "Urla-
    Seferihisar yolu") is not evidence of a Seferihisar story.
    """
    value = normalized(text or '')
    for name in _EVIDENCE + _PLACES:
        for match in re.finditer(r'\b' + re.escape(name) + r'\b', value):
            if not re.match(r'\s+' + STREET, value[match.end():]):
                return True
    return False


# Owner, 23 Dec 2026 ("Hepsi için evet", task #77): events at Bademler Sanat
# Köyü (an Urla venue near Seferihisar) stay published as the one exception.
# Only that venue named as the event's location; other Bademler or Urla
# content is still held, and the theatre rule above is unchanged.
EXEMPT_VENUE = re.compile(r'\bbademler sanat k[oö]y\w*')


def exempt_venue(location: str) -> bool:
    return bool(EXEMPT_VENUE.search(normalized(location or '')))


def _place_reason(item):
    """Owner, 14 Dec 2026: "Sadece Seferihisar" — Seferihisar content only.

    Until then nearby İzmir items (Urla, Güzelbahçe, Özdere…) passed through
    `domain.local`; 13 Dec 2026 only held news from another province. Now a
    news story, announcement or event without Seferihisar evidence is held,
    so it also leaves the weekly/monthly selections (`schedule.prepare_digest`)
    and any queued card (`post_reason`).

    * News: Seferihisar evidence in the title, text or location.
    * Event: the venue decides — a Seferihisar venue passes, another district's
      venue is held; with no named venue, the title (or else the whole text)
      must name Seferihisar and no other district. Bademler Sanat Köyü is the
      single owner-approved outside venue (`EXEMPT_VENUE`, 23 Dec 2026).

    Official weather warnings (MGM, category weather) and AFAD records keep
    their own readers' rules; power cuts and theatre keep theirs above.
    """
    if item.get('kind') not in ('news', 'event') or item.get('category') in SERVICE_CATEGORIES \
            or item.get('source_id') in SERVICE_SOURCES:
        return None
    title, description = item.get('title') or '', item.get('description') or ''
    location = item.get('location') or ''
    if item.get('kind') == 'news':
        return None if evidence(title + '\n' + description + '\n' + location) else 'news_outside_district'
    if evidence(location) or exempt_venue(location):
        return None
    if foreign(location):
        return 'event_outside_district'
    if evidence(title) and not foreign(title):
        return None
    text = title + '\n' + description
    return None if evidence(text) and not foreign(text) else 'event_outside_district'


def reason(item: dict | None) -> str | None:
    """Why an item is not published at all under the owner's rules, or None."""
    if not item:
        return None
    if survey_like(item):
        return 'survey_excluded'
    # Sahip 7 Dec 2026: "Reklam içerikleri olmasın"; one firm's own promotion.
    from .promotion import reason as promotion_reason
    if found := promotion_reason(item):
        return found
    if outage_notice(item):
        return _outage_reason(item)
    if theatre_like(item):
        return _theatre_reason(item)
    return _place_reason(item)


def feed_reason(item: dict | None) -> str | None:
    """Why an item cannot be part of a feed post (a card or a digest), or None."""
    if found := reason(item):
        return found
    return 'theatre_story_only' if item and theatre_like(item) else None


def scope(item: dict) -> dict:
    """Keep only the Seferihisar lines of a multi-district power-cut notice.

    Lines naming another district are dropped. A notice whose title or a
    single line names both Seferihisar and another district cannot be split
    without rewriting the source, so it is left as is and `reason` withholds it.
    """
    if not outage_notice(item) or item.get('kind') != 'news' or foreign(item.get('title', '')):
        return item
    lines = (item.get('description') or '').splitlines()
    if not any(seferihisar(line) and not foreign(line) for line in lines):
        return item
    if any(seferihisar(line) and foreign(line) for line in lines):
        return item
    kept = [line for line in lines if not foreign(line)]
    if len(kept) == len(lines):
        return item
    return {**item, 'description': '\n'.join(kept).strip()}


def post_reason(post: dict, items: dict[str, dict]) -> str | None:
    """A queued card for, or a digest naming, an item outside the owner's rules.

    A theatre card queued as a feed post before 2 Dec 2026 is held until the
    next run rewrites it as a story-only card; a digest naming theatre is held.
    """
    from .schedule import post_references
    story = tuple(post.get('formats') or ()) == STORY_ONLY
    for item in post_references(post, items):
        if found := (reason(item) if story else feed_reason(item)):
            return found
    return None
