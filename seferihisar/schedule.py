from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, time, timedelta

from .domain import TZ, canonical, digest, normalized, parse_date
from .editor import caption, caption_with_hashtags, digest_hashtags, event_date_label, event_title, excerpt, headline, news_body, plain_source_text
from .media_caption import generated_image_caption, kept_photo_credit
from .store import Store
from .timeliness import publication_reason
from . import event_metadata

SLOTS = (time(8, 30), time(12, 30), time(15), time(18, 30), time(21))
SOURCE_MAX_AGE = timedelta(hours=1)


def blocked_sources(store: Store) -> set[str]:
    """Sources the last run could not read; `<id>:event` when only a detail page failed.

    28 Dec 2026: one Ege Telgraf article page answering 403 blocked every other
    story of that paper in 29 of 100 runs. Its list was read, so its news stays
    under the one-hour rule below. An event still needs its own page: that page
    is where a cancellation would appear.
    """
    import json
    latest = store.rows("SELECT errors FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1")
    return {e["source_id"] + (":event" if str(e.get("code") or "").startswith("detail_") else "")
            for e in json.loads(latest[0]["errors"])} if latest else set()


def source_current(item: dict, at: datetime, failed: set[str]) -> bool:
    seen = parse_date(item.get("last_seen"))
    if publication_reason(item, at):
        return False
    if item["kind"] == "event" and item["source_id"] + ":event" in failed:
        return False
    return item["source_id"] not in failed and seen is not None and at - SOURCE_MAX_AGE <= seen <= at + timedelta(minutes=5)


def post_references(post: dict, items: dict[str, dict]) -> list:
    """Items a post depends on. A digest names its events, because recurring
    sessions share one URL and a stale sibling must not block the current one.
    A card naming several sessions of one show depends on each of them."""
    if post.get("session_ids"):
        return [items.get(key) for key in post["session_ids"]]
    if post.get("item_id"):
        return [items.get(post["item_id"])]
    if post.get("event_ids"):
        return [items.get(key) for key in post["event_ids"]]
    by_url = {url: i for i in items.values() for url in i.get("sources", []) + [i["url"]]}
    return [by_url.get(url) for url in post["source_urls"]]


# One show, one venue, one day: followers get one announcement and one of each
# reminder, naming every session. 5 Nov 2026: the 15:30 and 19:00 sessions of
# one play went out as two identical feed posts three hours apart.
SHOW_KINDS = ("announcement", "reminder_3d", "reminder_day")


def show_key(item: dict) -> tuple | None:
    if item.get("kind") != "event" or item.get("category") == "outage":
        return None
    start = parse_date(item.get("start"))
    if not start or not item.get("url"):
        return None
    return canonical(item["url"]), normalized(item.get("location") or ""), start.date()


def show_sessions(items, at: datetime, failed: set[str]) -> dict[tuple, list[dict]]:
    """Current scheduled sessions per show day, earliest first."""
    shows: dict[tuple, list[dict]] = {}
    for item in items:
        key = show_key(item)
        if key and item["status"] in ("scheduled", "rescheduled") and source_current(item, at, failed):
            shows.setdefault(key, []).append(item)
    for sessions in shows.values():
        sessions.sort(key=lambda i: (i["start"], i["id"]))
    return shows


def with_session_times(item: dict, sessions: list[dict]) -> dict:
    """The lead session's card lists each verified start time of that day.

    Only sessions the latest reading still showed are named: a record the
    source has just dropped stays current for an hour, and on 5 Nov 2026 such
    a record was a session that never existed.
    """
    latest = max((s.get("last_seen") or "" for s in sessions), default="")
    sessions = [s for s in sessions if (s.get("last_seen") or "") == latest]
    if item["id"] not in {s["id"] for s in sessions}:
        return item
    times = sorted({parse_date(s["start"]).strftime("%H:%M") for s in sessions})
    if len(sessions) < 2 or len(times) < 2 or not all(s.get("time_known") for s in sessions):
        return item
    return {**item, "session_times": times, "session_ids": [s["id"] for s in sessions]}


def session_card(item: dict, post: dict, items: dict[str, dict]) -> dict | None:
    """The item as its card was written; None when a named session is gone."""
    if not post.get("session_ids"):
        return item
    sessions = [items.get(key) for key in post["session_ids"]]
    if not all(sessions):
        return None
    card = with_session_times(item, sessions)
    return card if card.get("session_ids") == post["session_ids"] else None


def next_slot(at: datetime, event: bool = False) -> datetime:
    slots = (time(15),) if event else SLOTS
    for slot in slots:
        candidate = datetime.combine(at.date(), slot, TZ)
        if candidate >= at:
            return candidate
    return datetime.combine(at.date() + timedelta(days=1), slots[0], TZ)


def prepare(store: Store, at: datetime, *, refresh_digests: bool = True):
    failed = blocked_sources(store)
    current = {i["id"]: i for i in store.items()}
    with store.db:
        for post in store.posts():
            if post["status"] not in ("prepared", "blocked_source"):
                continue
            references = post_references(post, current)
            from .district import post_reason as district_reason
            from .publication_policy import post_reason, outage_disabled, OUTAGE_DISABLED
            if outage_disabled(post):
                # Sahip 24 Dec 2026: no cut stories. An unclaimed cut card and its
                # story are retired with the reason, not left to pile up as drafts.
                store.withhold(post["id"], OUTAGE_DISABLED, at.isoformat())
                store.db.execute("UPDATE posts SET status='superseded' WHERE id=?", (post["id"],))
                continue
            if outside := district_reason(post, current):
                # Owner rules (22 Nov, 1 and 2 Dec 2026): queued cards of other
                # districts' power cuts and theatre, and of surveys, stay
                # unpublished with the reason; a Seferihisar theatre card
                # queued as a feed post waits for its story-only rewrite below.
                store.withhold(post["id"], outside, at.isoformat())
            valid = (not outside and bool(references) and all(item and source_current(item, at, failed) for item in references)
                     and post_reason(store, post, at) is None)
            store.db.execute("UPDATE posts SET status=? WHERE id=?", ("prepared" if valid else "blocked_source", post["id"]))
    from .publication_policy import CLAIMED
    announced = {p.get("item_id") for p in store.posts() if p["status"] in CLAIMED}
    every = {i["id"]: i for i in store.items()}
    shows = show_sessions(every.values(), at, failed)
    show_claims: dict[tuple, set[str]] = {}
    for p in store.posts():
        if (p["status"] in CLAIMED and p.get("item_id") in every and p["kind"] in SHOW_KINDS
                and not p.get("publish_format")):
            show_claims.setdefault((show_key(every[p["item_id"]]), p["kind"]), set()).add(p["item_id"])
    for item in store.items():
        from .quality import news_editorial_reason
        if reason := news_editorial_reason(item):
            store.withhold(item['id']+':editorial', reason, at.isoformat())
            continue
        if not source_current(item, at, failed):
            continue
        from .district import reason as district_reason
        if district_reason(item):
            continue
        if item["kind"] == "news":
            if at - parse_date(item["published_at"]) > timedelta(days=7):
                continue
            urgent = item["category"] in ("outage", "weather", "transport")
            from .publication_policy import evening_news_item
            due_now = urgent or evening_news_item(item, at, bonus=False)
            queue_item(store, item, "news", at if due_now else next_slot(at), at)
            continue
        start = parse_date(item["start"])
        if item['category']=='outage':
            from .publication_policy import outage_disabled
            # Sahip 24 Dec 2026: planned cuts are no longer announced at all.
            if parse_date(item['end'])>at and not outage_disabled(item):
                queue_item(store,item,'cancellation' if item['status']=='cancelled' else 'update' if item['revision']>1 else 'announcement',at,at)
            continue
        if item["status"] in ("cancelled", "postponed"):
            queue_item(store, item, "cancellation" if item["status"] == "cancelled" else "update", at, at)
            continue
        if start.date() < at.date():
            continue
        # Followers can only be told of a change to something they were told about.
        if item["revision"] > 1 and item["id"] not in announced:
            with store.db:
                store.db.execute("UPDATE posts SET status='superseded' WHERE item_id=? AND kind='update' AND status IN ('prepared','blocked_source')", (item["id"],))
        key = show_key(item)
        sessions = shows.get(key, [item])
        lead = sessions[0]["id"] == item["id"]
        card = with_session_times(item, sessions) if lead else item

        def show_post(kind, due):
            claimed_by = show_claims.get((key, kind), set())
            if item["id"] in claimed_by:
                # Its own card is out; its paired story must still follow.
                queue_item(store, card, kind, due, at)
            elif not lead or claimed_by:
                # A later session never repeats what another one already said.
                retire_session_post(store, item, kind)
            else:
                queue_item(store, card, kind, due, at)

        if item["revision"] > 1 and item["id"] in announced:
            queue_item(store, item, "update", at, at)
        elif start <= at + timedelta(days=30):
            show_post("announcement", min(next_slot(at, event=True), start) if item.get("time_known") else at)
        days = (start.date() - at.date()).days
        # A delayed run catches the 3-day reminder on days 2/1; never posts it after the event.
        if 0 < days <= 3:
            show_post("reminder_3d", at)
        if days == 0 and (not item.get("time_known") or start >= at):
            show_post("reminder_day", at)
    # Expire stale prepared posts, including reminders whose event has passed.
    current = {i["id"]: i for i in store.items()}
    with store.db:
        for post in store.posts():
            item = current.get(post.get("item_id"))
            if post["status"] not in ("prepared", "blocked_source"):
                continue
            if not item:
                if post["kind"] in ("weekly", "monthly") and parse_date(post["due_at"]) < at - timedelta(days=2):
                    store.db.execute("UPDATE posts SET status='expired' WHERE id=?", (post["id"],))
                continue
            from .timeliness import EXPIRED, deadline_passed
            expired = publication_reason(item, at) in EXPIRED or deadline_passed(item, at) is not None
            expired |= post["kind"] in ("reminder_3d", "reminder_day") and parse_date(post["created_at"]).date() != at.date()
            if expired:
                store.db.execute("UPDATE posts SET status='expired' WHERE id=?", (post["id"],))
    # Dispatch revalidates the original references. Replacing an expired slide
    # here would approve different content under an already-deployed image URL.
    # Only normal research rebuilds editions together with their Pages media.
    if refresh_digests:
        prepare_digest(store, at, "weekly", 7)
        prepare_digest(store, at, "monthly", 30)
        from .local_series import prepare as prepare_series
        prepare_series(store, at)
    from .local_series import expired as series_expired
    with store.db:
        for post in store.posts():
            if post['status'] in ('prepared', 'blocked_source') and series_expired(post, at):
                store.db.execute("UPDATE posts SET status='expired' WHERE id=?", (post['id'],))
    from .story_identity import repeat
    from .publication_policy import duplicate_reason, post_reason
    for post in store.posts():
        if post['status'] != 'prepared':
            continue
        reason = (post_reason(store, post, at) or duplicate_reason(store, post)
                  or ('duplicate_story' if repeat(store, post) else None))
        if reason:
            with store.db:
                store.db.execute("UPDATE posts SET status='blocked_source' WHERE id=? AND status='prepared'", (post['id'],))
            store.withhold(post['id'], reason, at.isoformat())


def retire_session_post(store: Store, item: dict, kind: str):
    """Supersede an unclaimed card another session of the same show covers."""
    key = digest(f"{item['id']}:{item['revision']}:{kind}")
    with store.db:
        store.db.execute("UPDATE posts SET status='superseded' WHERE id=? AND status IN ('prepared','blocked_source')", (key,))
        # Its story frames follow the parent card.
        store.db.execute("UPDATE posts SET status='superseded' WHERE json_extract(payload,'$.parent_post_id')=? "
                         "AND status IN ('prepared','blocked_source')", (key,))


def queue_item(store: Store, item: dict, kind: str, due: datetime, at: datetime):
    from .editor import editorial_category
    days = (parse_date(item["start"]).date() - at.date()).days if item["kind"] == "event" else None
    title = headline(item, kind)
    if kind == "reminder_3d" and days != 3:
        title = f"{days} gün kaldı: {event_title(item)}"
    key = digest(f"{item['id']}:{item['revision']}:{kind}")
    from .district import STORY_ONLY, theatre_like
    # Owner rule (2 Dec 2026): theatre goes out as a story only.
    formats = (list(STORY_ONLY) if theatre_like(item)
               else ["carousel", "story"] if item["kind"] == "event" and item['category'] != 'outage'
               else ["feed", "story"])
    post = {"id": key, "item_id": item["id"], "revision": item["revision"], "kind": kind,
                 "due_at": due.isoformat(), "title": title, "caption": caption(item, title),
                 "category": editorial_category(item), "source_urls": item["sources"],
                 "slides": [{"title": title, "body": slide_body(item)}],
                 "created_at": at.isoformat(), "formats": formats}
    if item.get("session_ids"):
        post["session_ids"] = list(item["session_ids"])
    if store.queue(post):
        return
    rows = store.rows("SELECT payload,status,revision FROM posts WHERE id=?", (key,))
    if not rows or rows[0]["status"] not in ("prepared", "blocked_source") or rows[0]["revision"] != item["revision"]:
        return
    # A wording/layout change may refresh an unclaimed card, but keeps its
    # identity and due date. Published, in-flight and uncertain claims are frozen.
    previous = json.loads(rows[0]["payload"])
    from .publication_policy import evening_news_item
    post["due_at"] = (min(parse_date(previous['due_at']), at).isoformat()
                      if evening_news_item(item, at, bonus=False) else previous["due_at"])
    post["created_at"] = previous["created_at"]
    if "illustration_keys" in previous:
        post["illustration_keys"] = previous["illustration_keys"]
    if 'source_photo_keys' in previous:
        post['source_photo_keys']=deepcopy(previous['source_photo_keys'])
    if 'card_layout' in previous:
        post['card_layout']=previous['card_layout']
    if 'brand_version' in previous:
        post['brand_version']=previous['brand_version']
    if "visual_review" in previous:
        post['visual_review'] = deepcopy(previous['visual_review'])
    post["caption"] = generated_image_caption(post["caption"], bool(post.get("illustration_keys")))
    post["caption"] = kept_photo_credit(post["caption"], previous)
    with store.db:
        store.db.execute("UPDATE posts SET payload=? WHERE id=? AND revision=? AND status IN ('prepared','blocked_source')",
                         (json.dumps(post, ensure_ascii=False), key, item["revision"]))


# A title, an initial or an ordinal takes a full stop mid-sentence: "Başkan Dr.
# Cemil Tugay" reached a card as "Başkan Dr." on 1 Nov.
NOT_A_SENTENCE_END = re.compile(r'(?:\b(?:dr|prof|doç|op|av|uzm|öğr|gör|arş|yrd|alb|mah|cad|sok|bul|no|tel|vb|vs|bkz|sn|ltd|şti)'
                                r'|\b\w|\d)\.$', re.I)
CARD_SUMMARY = 280


def card_location(item: dict) -> str | None:
    """Use the named venue; leave its explicit street address in the caption."""
    location = event_metadata.location(item)
    if (item.get('source_id') in ('bubilet-bademler', 'biletinial-bademler') and location
            and location.startswith('Bademler Sanat Köyü ')):
        return 'Bademler Sanat Köyü'
    if location and " · " in location:
        venue, address = location.split(" · ", 1)
        if venue.strip() and re.search(r"\b(?:mahalle\w*|mah\.?|cadde\w*|cad\.?|sokak\w*|sok\.?|adres)\b|\bno\s*[:.]", address, re.I):
            return venue.strip()
    return location


def card_summary(body: str) -> str:
    """Whole sentences up to the card's five lines; the caption keeps the rest."""
    if len(body) <= CARD_SUMMARY and re.search(r'[.!?…]["”’)]?$', body):
        return body
    endings = [match.end() for match in re.finditer(r'[.!?…]["”’)]?(?=\s|$)', body[:CARD_SUMMARY])
               if match.end() >= 80 and not NOT_A_SENTENCE_END.search(body[:match.end()])]
    return body[:endings[-1]] if endings else excerpt(body, CARD_SUMMARY)


def slide_body(item: dict) -> str:
    if item["kind"] == "news":
        return card_summary(news_body(item))
    if item['category']=='outage':
        return event_date_label(item)+'\n\nEtkilenen bölge: '+(item.get('location') or 'Açıklanmadı')+'\n\nMahalle ve sokak ayrıntıları için resmî duyuruyu kontrol edin.'
    details = [event_date_label(item)]
    if location := card_location(item):
        details.append(location)
    if organizer := event_metadata.organizer(item):
        details.append("Düzenleyen: " + organizer)
    if item.get("free") is True:
        details.append("Ücretsiz")
    elif item.get("price"):
        currency = 'TL' if (item.get('currency') or '').upper() == 'TRY' else item.get('currency')
        details.append("Ücret: " + item["price"] + (" " + currency if currency else ""))
    elif item.get("free") is False:
        details.append("Ücretli")
    return "\n\n".join(details)


def prepare_digest(store: Store, at: datetime, kind: str, days: int):
    if kind == "weekly":
        period = (at.date() - timedelta(days=at.weekday())).isoformat()
        # 14 Dec 2026, "Sadece Seferihisar": selections hold Seferihisar events only.
        title = "Seferihisar’da Bu Hafta"
    else:
        period = at.strftime("%Y-%m")
        title = "Seferihisar Etkinlik Takvimi"
    failed = blocked_sources(store)
    from .district import feed_reason
    # Short festivals can remain in an edition after their first day. A long
    # program/annual series is not evidence of a continuous current occurrence.
    upcoming = [e for e in store.items("event")
                if e["status"] in ("scheduled", "rescheduled")
                and e['category']!='outage' and feed_reason(e) is None
                and parse_date(e["start"]).date() <= at.date() + timedelta(days=days)
                and parse_date(e["end"]).date() >= at.date()
                and (not e.get("time_known") or parse_date(e["end"]) > at)
                and (parse_date(e["start"]).date() >= at.date()
                     or parse_date(e["end"]).date() - parse_date(e["start"]).date() <= timedelta(days=6))]
    events = sorted((e for e in upcoming if source_current(e, at, failed)), key=lambda e: e["start"])
    if not events:
        with store.db:
            store.db.execute("UPDATE posts SET status=? WHERE id=? AND status IN ('prepared','blocked_source')", ("blocked_source" if upcoming else "superseded", digest(kind + ":" + period)))
        return
    # Refresh an unpublished digest when events change; never repeat a published edition.
    key = digest(kind + ":" + period)
    existing = next((p for p in store.posts() if p["id"] == key), None)
    if existing and existing["status"] not in ("prepared", "blocked_source"):
        return
    selected = events[:9]  # Meta carousel cover + 9 slides; do not imply a complete calendar.
    description = f"{at.strftime('%d.%m.%Y')} itibarıyla önümüzdeki {days} gün için doğrulanmış etkinliklerden seçki."
    cover = (at.strftime('%d.%m.%Y') + ' – ' + (at + timedelta(days=days)).strftime('%d.%m.%Y')
             + f'\n\n{len(selected)} etkinlikten seçki\n\n'
             + '\n\n'.join(excerpt(event_title(e), 85) + '\n' + event_date_label(e, include_time=False) for e in selected[:3]))
    if len(selected) > 3:
        cover += '\n\nDevamı sonraki kartlarda →'
    slides = [{"title": title, "body": cover}] + [{"title": event_title(e), "body": slide_body(e), "category": e["category"]} for e in selected]
    content = "\n\n".join([title, description] + [event_title(e) + " · " + event_date_label(e, include_time=False) + "\nKaynak: " + plain_source_text(e["source_name"]) + "\n" + e["url"] for e in selected])
    post = {"id": key, "kind": kind, "revision": 1, "due_at": next_slot(at, event=True).isoformat(),
            "title": title, "caption": caption_with_hashtags(content, digest_hashtags(selected)), "category": "event", "slides": slides,
            "source_urls": [e["url"] for e in selected], "event_ids": [e["id"] for e in selected],
            "created_at": at.isoformat(), "formats": ["carousel", "story"]}
    if existing:
        # Keep original due date so frequent runs cannot postpone it indefinitely.
        post["due_at"] = existing["due_at"]
        # The publisher refreshes text with illustration generation disabled.
        # Retain bindings only while each event still occupies the same slide.
        if (existing["source_urls"] == post["source_urls"]
                and len(existing["slides"]) == len(post["slides"])
                and "illustration_keys" in existing):
            post["illustration_keys"] = deepcopy(existing["illustration_keys"])
            if 'visual_review' in existing:
                post['visual_review'] = deepcopy(existing['visual_review'])
        post["caption"] = generated_image_caption(post["caption"], bool(post.get("illustration_keys")))
        with store.db:
            store.db.execute("UPDATE posts SET payload=?,status='prepared' WHERE id=?", (json.dumps(post, ensure_ascii=False), key))
    else:
        store.queue(post)


