"""Owner publication limits and immutable-card repeat protection.

Independent weather/pharmacy tables are deliberately outside the news budget.
Claimed rows are observations, never reset or rewritten to recover a slot.
"""
import json
import re
from datetime import date, datetime, time, timedelta

from .domain import TZ, normalized, parse_date

NEWS_DAILY_LIMIT = 3
NEWS_EVENING_LIMIT = 4
OUTAGE_STORY_LIMIT = 2
OUTAGE_STORY_HOURS = (time(8, 30), time(21))
# Sahip 24 Aralık 2026: "kesinti story'leri paylaşılmasın". Planned power and
# water cut notices are no longer queued, published or mirrored; a card already
# waiting is retired with `OUTAGE_DISABLED`. Theatre and revised-event stories,
# which share the story-only path, and weather/pharmacy stories are unaffected.
OUTAGE_STORIES_ENABLED = False
OUTAGE_DISABLED = 'outage_stories_disabled'
EVENING_EFFECTIVE_FROM = date.min
CLAIMED = frozenset(('publishing', 'published', 'uncertain'))
# Owner decision, 14 Nov 2026 (both factories, from 15 Nov): there is no daily
# publication cap. A current news article goes out in the run that finds it,
# however many arrive that day; it does not wait for a timetable slot. The
# timetable, the 45-minute gap and the limits above stay for history only.
CAPS_LIFTED_FROM = date(2026, 11, 15)
IMMEDIATE_HOURS = (time(7), time(23, 30))
# "Current": the source dated it within a day, and this factory first saw it
# recently, so a deploy or an overnight pause never dumps an old backlog.
IMMEDIATE_SOURCE_AGE = timedelta(hours=24)
IMMEDIATE_FIRST_SEEN = timedelta(hours=8)
# Bounds one run; the rest follow in the next run, minutes later.
IMMEDIATE_PER_RUN = 4
IMMEDIATE_GAP_SECONDS = 90


def caps_lifted(at):
    return at.astimezone(TZ).date() >= CAPS_LIFTED_FROM


def immediate_news_item(item, at):
    """A current news article this factory has just found."""
    local = at.astimezone(TZ)
    if (not caps_lifted(local) or item.get('kind') != 'news'
            or not IMMEDIATE_HOURS[0] <= local.time().replace(tzinfo=None) < IMMEDIATE_HOURS[1]):
        return False
    published, first = parse_date(item.get('published_at')), parse_date(item.get('first_seen'))
    return bool(published and first and at - IMMEDIATE_SOURCE_AGE <= published <= at
                and at - IMMEDIATE_FIRST_SEEN <= first <= at)


def story_only(value):
    """Owner decisions: a power cut (31 Oct), a revised event card (1 Nov) and
    theatre (2 Dec, a card queued with `district.STORY_ONLY`) never take a feed slot."""
    from .district import STORY_ONLY
    if tuple(value.get('formats') or ()) == STORY_ONLY:
        return True
    if value.get('category') == 'outage':
        return 'elektrik' in normalized(value.get('title', ''))
    return value.get('kind') == 'update'


def outage_disabled(value):
    """A cut notice (source item, card or story) the owner switched off.

    Source items: a planned-cut event. Cards and stories (they carry
    `slides`): any announcement/update/cancellation of a cut, and a cut news
    card that could only go out as a story. A cut news card with a feed slot
    is ordinary news and keeps every other rule (its own real photograph).
    """
    if OUTAGE_STORIES_ENABLED or value.get('category') != 'outage':
        return False
    return value.get('kind') != 'news' or (bool(value.get('slides')) and story_only(value))


def evening_enabled(at):
    return at.astimezone(TZ).date() >= EVENING_EFFECTIVE_FROM


def evening_window(at):
    local = at.astimezone(TZ)
    return evening_enabled(local) and time(20) <= local.time().replace(tzinfo=None) < time(23, 30)


def news_windows(day, base_slots):
    windows = [(datetime.combine(day, slot, TZ), datetime.combine(day, slot, TZ) + timedelta(hours=1), False)
               for slot in base_slots]
    if day >= EVENING_EFFECTIVE_FROM:
        windows += [(datetime.combine(day, time(20), TZ), datetime.combine(day, time(21), TZ), True),
                    (datetime.combine(day, time(22), TZ), datetime.combine(day, time(23, 30), TZ), True)]
    return sorted(windows)


def dispatch_window(at, base_slots):
    at = at.astimezone(TZ)
    return next((window for window in reversed(news_windows(at.date(), base_slots))
                 if window[0] <= at < window[1]), None)


def evening_news_item(item, at, *, bonus=True):
    """Only a new, first source edition; discovery/retimestamping is not news."""
    at = at.astimezone(TZ)
    published, first = parse_date(item.get('published_at')), parse_date(item.get('first_seen'))
    start = datetime.combine(at.date(), time(20), TZ)
    cutoff = datetime.combine(at.date(), time(23), TZ)
    return bool(evening_window(at) and item.get('kind') == 'news'
                and (not bonus or item.get('revision') == 1) and published and first
                and start <= published.astimezone(TZ) < cutoff
                and published <= at and start <= first.astimezone(TZ) <= at)


def day_claims(store, at, *, story=False):
    day = at.astimezone(TZ).date()
    return [p for p in store.posts() if p['status'] in CLAIMED
            and (p.get('publish_format') == 'story') == story
            and not (story and story_only(p))
            and (stamp := parse_date(p.get('published_at'))) is not None
            and stamp.astimezone(TZ).date() == day]


def outage_story_claims(store, at):
    day = at.astimezone(TZ).date()
    return [p for p in store.posts() if p['status'] in CLAIMED
            and p.get('publish_format') == 'story' and story_only(p)
            and (stamp := parse_date(p.get('published_at'))) is not None
            and stamp.astimezone(TZ).date() == day]


def outage_story_due(item, at):
    if item.get('kind') != 'event':
        return True
    start, end = parse_date(item.get('start')), parse_date(item.get('end'))
    if not start or not end or end <= at:
        return False
    # A cut matters only when close; a changed event matters until it happens.
    return (item.get('category') != 'outage'
            or start.astimezone(TZ).date() <= at.astimezone(TZ).date() + timedelta(days=1))


SHOW_STORY_KINDS = ('announcement', 'reminder_3d', 'reminder_day')


def outage_story_parents(store, at):
    """Today's and tomorrow's cuts, nearest area first.

    `duplicate_reason` blocks the story of an unchanged card, so the many
    revisions of one cut stay one story while a real change gets its own.
    """
    from .selection import prioritize
    items = {i['id']: i for i in store.items()}
    ready = {p.get('parent_post_id') for p in store.posts()
             if p['status'] == 'prepared' and p.get('publish_format') == 'story'}
    # A theatre announcement waits for its timetable slot, as its feed would,
    # and one show gets one announcement or reminder story a day.
    told = {p.get('item_id') for p in outage_story_claims(store, at) if p.get('kind') in SHOW_STORY_KINDS}
    parents = [p for p in store.posts() if p['status'] == 'prepared' and p['id'] in ready and story_only(p)
               and not outage_disabled(p) and parse_date(p['due_at']) <= at
               and not (p.get('kind') in SHOW_STORY_KINDS and p.get('item_id') in told)
               and p.get('item_id') in items and outage_story_due(items[p['item_id']], at)]
    return prioritize(store, parents, at)


def fourth_parent(store, parent, at):
    stamp = parse_date(parent.get('published_at'))
    claims = day_claims(store, at)
    return bool(stamp and parent['status'] == 'published'
                and sum(parse_date(p['published_at']) <= stamp for p in claims) == NEWS_EVENING_LIMIT
                and parent['id'] in {p['id'] for p in claims})


def evening_post(store, post, at, *, story=False, bonus=True):
    parent = post
    if story:
        parent = next((p for p in store.posts() if p['id'] == post.get('parent_post_id')), None)
        if not parent or post.get('story_index') != 0 or not fourth_parent(store, parent, at):
            return False
    if parent.get('kind') != 'news' or not parent.get('item_id'):
        return False
    item = next((i for i in store.items() if i['id'] == parent['item_id']), None)
    return bool(item and item['revision'] == parent.get('revision')
                and evening_news_item(item, at, bonus=bonus) and not owner_exclusion(parent))


def evening_summary(at):
    return {'enabled': evening_enabled(at), 'normal_daily_feed_limit': NEWS_DAILY_LIMIT,
            'normal_daily_story_limit': NEWS_DAILY_LIMIT, 'absolute_daily_feed_limit': NEWS_EVENING_LIMIT,
            'absolute_daily_story_limit': NEWS_EVENING_LIMIT, 'source_hours': '20:00–22:59',
            'publication_cutoff': '23:30', 'source_first_edition_required': True,
            'extra_story': 'first_matching_story_of_fourth_feed'}


# Owner decision, 17 Nov 2026: the weekly Bademler Sanat Köyü tile ("çini")
# workshops are not to be shared again in any format. The whole word only:
# "Çini", "ÇİNİ" and ASCII "cini" match; "Çinili", "çinici" do not.
CINI = re.compile(r'\b[çc]ini\b')
# Single stories the owner asked to hold, by the exact Instagram media code.
# 29 Dec 2026: the cover of SeferihisarLife's Hamsi Festivali reel may be an AI
# picture ("Tut o zaman"). Other outlets' stories about the festival stay open.
HELD_MEDIA = frozenset(('DhgOPv0B9p-',))
MEDIA_CODE = re.compile(r'instagram\.com/(?:p|reel|tv)/([\w-]+)')


def held_media(value):
    """An item (`url`, `sources`) or a card or story (`source_urls`) made from a held post."""
    links = [value.get('url')]
    for key in ('sources', 'source_urls'):
        links += value[key] if isinstance(value.get(key), (list, tuple)) else []
    return any(code in HELD_MEDIA for link in links if isinstance(link, str)
               for code in MEDIA_CODE.findall(link))


def owner_exclusion(value):
    """The specifically declined classes, not all sport/yoga/art content.

    A post is checked by its own title and its slide titles, so a queued digest
    that still lists a declined event is stopped at publication time too.
    """
    if held_media(value):
        return 'owner_excluded'
    title = normalized(value.get('title') or '')
    # 27 Dec 2026: the declined weekly class came back as "Canan Altan ile Hatha
    # Yoga" (same venue, days and fee), 17 dates with a card for each.
    if re.search(r'\bcanan (?:tutal|altan)\b', title) and 'hatha yoga' in title:
        return 'owner_excluded'
    if value.get('kind') != 'news':
        slides = value.get('slides') if isinstance(value.get('slides'), list) else []
        titles = [title] + [normalized(s.get('title') or '') for s in slides
                            if isinstance(s, dict) and isinstance(s.get('title'), str)]
        if any(CINI.search(t) for t in titles):
            return 'owner_excluded'
    return None


def daily_limit_reason(store, at, post=None, *, story=False):
    if caps_lifted(at):
        return None
    if story and post and story_only(post):
        return 'daily_limit' if len(outage_story_claims(store, at)) >= OUTAGE_STORY_LIMIT else None
    count = len(day_claims(store, at, story=story))
    if count < NEWS_DAILY_LIMIT:
        return None
    if count == NEWS_DAILY_LIMIT and post and evening_post(store, post, at, story=story):
        return None
    return 'daily_limit'


def post_reason(store, post, at):
    """A new delivery must still describe the original current occurrence."""
    if owner_exclusion(post):
        return 'owner_excluded'
    from .district import post_reason as district_reason
    if reason := district_reason(post, {i['id']: i for i in store.items()}):
        return reason
    if post.get('item_id'):
        item = next((i for i in store.items() if i['id'] == post['item_id']), None)
        if not item or item['revision'] != post.get('revision'):
            return 'stale_parent'
    if post.get('publish_format') == 'story':
        parent = next((p for p in store.posts() if p['id'] == post.get('parent_post_id')), None)
        if story_only(post):
            # No feed goes first, so the parent stays unclaimed until the cut ends.
            if (not parent or parent['status'] != 'prepared' or post.get('story_index') != 0
                    or post.get('revision') != parent.get('revision')):
                return 'stale_parent'
            return None
        stamp = parse_date(parent.get('published_at')) if parent else None
        if (not parent or parent['status'] != 'published' or not stamp
                or stamp.astimezone(TZ).date() != at.astimezone(TZ).date()
                or not at - timedelta(hours=1) <= stamp <= at
                or post.get('story_index') != 0
                or post.get('revision') != parent.get('revision')
                or owner_exclusion(parent)):
            return 'stale_parent'
    return None


def card_key(post):
    """Use the frozen displayed facts; a mutable source revision is not news."""
    slides = post.get('slides')
    if not isinstance(slides, list) or not slides:
        return None
    values = []
    for slide in slides:
        if not isinstance(slide, dict) or not all(isinstance(slide.get(k), str) for k in ('title', 'body')):
            return None
        values.append([normalized(slide['title']), normalized(slide['body'])])
    if sum(len(''.join(v)) for v in values) < 30:
        return None
    return json.dumps([post.get('category'), values], ensure_ascii=False)


def story_pixels(post):
    proof = post.get('visual_review')
    return (proof.get('assets', {}).get(post.get('story_asset'))
            if isinstance(proof, dict) else None)


def unchanged_update(store, post):
    """A new source revision says nothing until a fact on the card has changed."""
    if post.get('kind') != 'update' or not story_only(post) or post.get('category') == 'outage':
        return False
    family = post.get('parent_post_id', post['id'])
    claims = [p for p in store.posts() if p.get('item_id') == post.get('item_id') and p['status'] in CLAIMED
              and p.get('published_at') and family not in (p['id'], p.get('parent_post_id'))]
    latest = max(claims, key=lambda p: parse_date(p['published_at']), default=None)
    return bool(latest) and latest['slides'][0]['body'] == post['slides'][0]['body']


def same_report_claimed(store, post):
    """Another source's copy of this report already went out as a news card
    (24 Dec 2026: agency stories arrive from several reviewed sites)."""
    from .same_story import WINDOW, retold, same_report, word_weights
    claimed = {p['item_id'] for p in store.posts() if p['status'] in CLAIMED and p.get('kind') == 'news'
               and p.get('item_id') and p['item_id'] != post['item_id'] and p.get('publish_format') != 'story'}
    if not claimed:
        return False
    items = {i['id']: i for i in store.items('news')}
    item = items.get(post['item_id'])
    stamp = parse_date((item or {}).get('published_at'))
    if not stamp:
        return False
    nearby = [i for i in items.values() if (when := parse_date(i.get('published_at'))) and abs(when - stamp) <= WINDOW]
    told = [items[other] for other in claimed if other in items]
    if any(same_report(item, old, nearby) for old in told):
        return True
    # One step further: DHA's own text and Haberler.com's edited copy may each
    # match only Sondakika.com's copy (24 Dec 2026, the Yalvaç chameleon).
    copies = [x for x in nearby if x['id'] != item['id'] and same_report(item, x, nearby)]
    if any(same_report(x, old, nearby) for x in copies for old in told):
        return True
    # 25 Dec 2026: another paper's own wording of a story that is already out.
    # The same single step, with one rewritten link at most, and never back to
    # another article of this item's own source.
    weight = word_weights(items.values())
    if any(retold(item, old, weight) for old in told):
        return True
    told = [old for old in told if old['source_id'] != item['source_id']]
    rewrites = [x for x in nearby if retold(item, x, weight)]
    return (any(retold(x, old, weight) for x in copies for old in told)
            or any(same_report(x, old, nearby) for x in rewrites for old in told))


def same_photograph_claimed(store, post):
    """The very picture on this news card is already on another story's card.

    26 Dec 2026: two texts of one story borrowed one photograph. Drafts may
    share it, because only one of them is meant to go out; nothing checked that
    when the second one was sent 2.5 minutes after the first.
    """
    keys = set(post.get('source_photo_keys', {}).values())
    if not keys:
        return False
    used = {}
    for table in ('source_photos', 'source_photo_uses'):
        for row in store.rows('SELECT id,payload FROM ' + table):
            evidence = json.loads(row['payload'])
            used[row['id']] = {evidence.get('sha256'), evidence.get('image_url')} - {None}
    own = set().union(*(used.get(key, set()) for key in keys))
    return bool(own) and any(
        own & used.get(key, set()) for old in store.posts()
        if old['status'] in CLAIMED and old.get('kind') == 'news' and old.get('publish_format') != 'story'
        and old.get('item_id') and old['item_id'] != post['item_id']
        for key in old.get('source_photo_keys', {}).values())


def duplicate_reason(store, post):
    """Identical rendered facts stay one delivery across revisions and restarts."""
    if unchanged_update(store, post):
        return 'duplicate_story'
    story = post.get('publish_format') == 'story'
    current_card, pixels = card_key(post), story_pixels(post) if story else None
    # 9 Nov 2026: seferihisarlife retitled an article published at 15:00 the day
    # before; revision 2 got a new card text and went out again at 08:32. A news
    # article has no "update" post, so once one revision is out it stays one
    # delivery. Power-cut stories keep their own real-change rule above.
    repeat_news = post.get('kind') == 'news' and post.get('item_id') and not story_only(post)
    if repeat_news and ((not story and same_photograph_claimed(store, post)) or same_report_claimed(store, post)):
        return 'duplicate_story'
    for old in store.posts():
        if (old['id'] == post['id'] or old['status'] not in CLAIMED
                or (old.get('publish_format') == 'story') != story):
            continue
        if repeat_news and old.get('kind') == 'news' and old.get('item_id') == post['item_id']:
            return 'duplicate_story'
        if (story and post.get('parent_post_id')
                and post['parent_post_id'] == old.get('parent_post_id')):
            return 'duplicate_story'
        if current_card and current_card == card_key(old):
            return 'duplicate_story'
        if pixels and pixels == story_pixels(old):
            return 'duplicate_story'
    return None
