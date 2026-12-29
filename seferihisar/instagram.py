"""Official Meta Graph API adapter with durable publication claims.

    Explicit publishing requires all three controls, public JPEG URLs and a test
    authorization. In-flight/uncertain publish attempts never auto-retry. Only
    Meta's explicit daily-limit refusal returns a claim to the queue.
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlsplit

import requests

from .domain import digest, parse_date
from .media_caption import generated_image_caption
from .store import Store
from .publication_policy import (NEWS_DAILY_LIMIT, OUTAGE_STORY_HOURS, daily_limit_reason, duplicate_reason, post_reason,
                                 day_claims, dispatch_window, evening_post, evening_window, outage_story_parents, story_only,
                                 caps_lifted, immediate_news_item, IMMEDIATE_PER_RUN, IMMEDIATE_GAP_SECONDS)


def delivery_error(exc: Exception) -> str:
    """A short code for the panel; never a response body, URL or token."""
    if isinstance(exc, requests.Timeout):
        return 'timeout'
    if isinstance(exc, requests.RequestException):
        return 'connection'
    if match := re.search(r'\(HTTP (\d{3})\)', str(exc)):
        return 'http_' + match[1]
    return 'media_processing' if str(exc).startswith('Meta media') else 'unverified_response'


class MetaAPIError(RuntimeError):
    """A failed Graph call: HTTP status plus Meta's numeric error code/subcode only.

    The message keeps its historical form; the body, URL and token are never kept.
    """
    def __init__(self, response):
        super().__init__(f"Meta API request failed (HTTP {response.status_code})")
        self.status = response.status_code
        self.code = self.subcode = None
        try:
            error = response.json().get('error')
        except (ValueError, AttributeError, TypeError):
            error = None
        if isinstance(error, dict):
            self.code = error.get('code') if type(error.get('code')) is int else None
            self.subcode = error.get('error_subcode') if type(error.get('error_subcode')) is int else None


def meta_error(exc: Exception) -> dict:
    """Public-safe diagnostics for a run log: a short code and Meta's numbers."""
    value = {'error': delivery_error(exc)}
    if isinstance(exc, MetaAPIError):
        value.update(meta_code=exc.code, meta_subcode=exc.subcode)
    return value


class Instagram:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
        self.account = os.getenv("INSTAGRAM_USER_ID", "")
        self.version = os.getenv("META_GRAPH_VERSION", "v25.0")
        if not re.fullmatch(r"v\d+\.0", self.version):
            raise ValueError("Invalid Graph API version")
        self.base = f"https://graph.facebook.com/{self.version}"

    def enabled(self) -> bool:
        return (os.getenv("INSTAGRAM_PUBLISH_ENABLED") == "true" and
                os.getenv("META_TESTS_COMPLETED") == "true" and
                os.getenv("INSTAGRAM_AUTH_MODE") == "facebook_login" and
                bool(self.token) and bool(re.fullmatch(r"\d+", self.account)))

    def call(self, path: str, method: str = "POST", **params) -> dict:
        response = self.session.request(method, f"{self.base}/{path}", headers={"Authorization": f"Bearer {self.token}"},
                                        params=params if method == "GET" else None,
                                        data=params if method != "GET" else None, timeout=(8, 30))
        # Do not propagate a response body, request URL, token or raw API error to logs.
        if not response.ok:
            raise MetaAPIError(response)
        return response.json()

    def quota_left(self) -> int | None:
        """Publications Meta still accepts from this account in its rolling 24 hours."""
        try:
            rows = self.call(f'{self.account}/content_publishing_limit', 'GET', fields='quota_usage,config').get('data')
            used, total = rows[0]['quota_usage'], rows[0]['config']['quota_total']
        except (requests.RequestException, RuntimeError, KeyError, IndexError, TypeError, AttributeError):
            return None
        return max(0, total - used) if type(used) is int and type(total) is int and used >= 0 and total > 0 else None

    def wait(self, container: str):
        for _ in range(10):
            state = self.call(container, "GET", fields="status_code").get("status_code")
            if state in ("FINISHED", "PUBLISHED"):
                return
            if state in ("ERROR", "EXPIRED"):
                raise RuntimeError("Meta media processing failed")
            time.sleep(2)
        raise RuntimeError("Meta media processing timed out")

    def container(self, images: list[str], caption: str, story: bool, ai_generated: bool = False) -> str:
        # Meta's AI info label (changelog 22 Jun 2026) is documented for feed
        # containers; on a carousel only the parent may carry it, never a child.
        label = {"is_ai_generated": "true"} if ai_generated and not story else {}
        if story:
            value = self.call(f"{self.account}/media", image_url=images[0], media_type="STORIES")["id"]
        elif len(images) == 1:
            value = self.call(f"{self.account}/media", image_url=images[0], caption=caption, **label)["id"]
        else:
            children = []
            for image in images[:10]:
                child = self.call(f"{self.account}/media", image_url=image, is_carousel_item="true")["id"]
                self.wait(child)
                children.append(child)
            value = self.call(f"{self.account}/media", media_type="CAROUSEL", children=",".join(children), caption=caption, **label)["id"]
        return value


QUOTA_FULL = 'quota_full'
# Meta's error reference: "reached maximum number of posts that is allowed to
# be published by Content Publishing API". The request was refused, not lost.
QUOTA_ERROR = (9, 2207042)


def quota_refused(exc: Exception) -> bool:
    return isinstance(exc, MetaAPIError) and (exc.code, exc.subcode) == QUOTA_ERROR


def quota_blocks(api, needed: int = 1) -> bool:
    """Whether Meta reports too little room, read before anything is claimed.

    Isparta, 26 Dec 2026: the account's 50th publication in 24 hours went out at 19:28;
    that post's story and the next two articles were then claimed, refused
    with HTTP 400 and lost as `uncertain`. An unreadable quota blocks nothing.
    """
    read = getattr(api, 'quota_left', None)
    left = read() if callable(read) else None
    return type(left) is int and left < needed


def ai_generated(post: dict) -> bool:
    """A post showing any generated illustration discloses it to Instagram."""
    return bool(post.get("illustration_keys"))


def publish_one(store: Store, at: datetime, site_url: str, assets: dict[str, dict], story: bool = False, adapter=None, checkpoint=None, *, target_id: str | None = None, paired_story: bool = False, exclude_event_ids: set[str] | None = None, editorial: bool = False, require_visual_review: bool = False, requested: bool = False, evening_only: bool = False, immediate: bool = False) -> dict:
    api = adapter or Instagram()
    if not api.enabled():
        return {"status": "disabled"}
    # An explicit manual publish must enforce the same source freshness rule.
    from .schedule import prepare
    prepare(store, at, refresh_digests=False)
    parsed = urlsplit(site_url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("A public HTTPS media base URL is required")
    if story:
        prepare_story_jobs(store, assets)
        prepare(store, at, refresh_digests=False)  # Newly created frames also need fresh source evidence.
    prepared = sorted((p for p in store.posts() if p["status"] == "prepared" and
                       (parse_date(p["due_at"]) <= at or (requested and target_id == p['id'] and (not story or paired_story)))
                       and (p.get("publish_format") == "story") == story), key=lambda p: p["due_at"])
    if not story:
        prepared = [p for p in prepared if not story_only(p)]
    else:
        # 23 Dec 2026: a story inheriting a generated picture is never picked.
        from .visual_policy import generated_scene
        prepared = [p for p in prepared if not generated_scene(p)]
    # Automatic announcements/reminders must not consume the daily feed slots
    # for the same event. Explicit corrections and cancellation notices remain eligible.
    if exclude_event_ids and not story:
        prepared = [p for p in prepared if p.get('item_id') not in exclude_event_ids
                    or p['kind'] not in ('announcement', 'reminder_3d', 'reminder_day')]
    if target_id:
        prepared = [p for p in prepared if p['id'] == target_id]
    if evening_only and not story:
        prepared = [p for p in prepared if evening_post(store, p, at, bonus=False)]
    if len(day_claims(store, at, story=story)) >= NEWS_DAILY_LIMIT:
        prepared = [p for p in prepared if daily_limit_reason(store, at, p, story=story) is None]
        if not prepared:
            return {'status': 'daily_limit'}
    if not story and (require_visual_review or isinstance(api, Instagram)):
        from .visual_policy import image_reason
        current_items = {i['id']: i for i in store.items()}
        visual_reasons = {p['id']: image_reason(p, current_items) for p in prepared}
        eligible_before_visual = bool(prepared)
        prepared = [p for p in prepared if visual_reasons[p['id']] is None]
        if eligible_before_visual and not prepared:
            reasons = set(visual_reasons.values())
            for status in ('article_scene_retired', 'generated_scene_retired'):
                if status in reasons:
                    return {'status': status}
            return {'status': 'awaiting_content_visual'}
    if editorial and not story:
        from .selection import EDITIONS, prioritize
        prepared = prioritize(store, prepared, at)
        # An edition leads the queue, so it must not hold the slot when it
        # cannot go out, and one a day leaves the other slots for news.
        taken = any(p['kind'] in EDITIONS for p in day_claims(store, at))
        prepared = [p for p in prepared if p['kind'] not in EDITIONS
                    or not taken and edition_ready(store, p, site_url, assets, api, require_visual_review)]
    post = prepared[0] if prepared else None
    if post:
        if reason := daily_limit_reason(store, at, post, story=story):
            return {'status': reason}
        if reason := post_reason(store, post, at) or duplicate_reason(store, post):
            return {'status': reason}
    recent = store.rows("SELECT payload FROM posts WHERE status IN ('publishing','published','uncertain')")
    import json
    recent_posts = [json.loads(row['payload']) for row in recent]
    # Only the first story card accompanying this already-published feed may
    # share its publication window. Other content retains the 45-minute limit.
    parent = next((p for p in store.posts() if post and p['id'] == post.get('parent_post_id') and p['status'] == 'published'), None)
    allowed_parent = parent['id'] if story and paired_story and post and post.get('story_index') == 0 and parent else None
    # A power-cut story waits for news, but like the weather it never delays news.
    if not (post and story_only(post)):
        recent_posts = [p for p in recent_posts if not (p.get('publish_format') and story_only(p))]
    # Current news found this run (and its own story) never waits out the gap.
    if not immediate and any(at - parse_date(p['published_at']) < timedelta(minutes=45) and p['id'] != allowed_parent for p in recent_posts):
        return {"status": "rate_limited"}
    if not prepared:
        return {"status": "empty"}
    media = ([post["story_asset"]] if story else assets.get(post["id"], {}).get("feed", []))
    if not media:
        return {"status": "media_missing"}
    if require_visual_review or isinstance(api, Instagram):
        from .visual_gate import deployed
        if reason := deployed(store, post, site_url, media, session=api.session, story=story):
            return {'status':reason}
    urls = [urljoin(site_url.rstrip("/") + "/", path) for path in media]
    # Verify media is deployed before container creation. No image upload API is used.
    for url in urls:
        response = api.session.head(url, timeout=15, allow_redirects=False)
        if response.status_code != 200 or not response.headers.get("Content-Type", "").startswith("image/jpeg"):
            return {"status": "media_not_deployed"}
    # A feed post waits until its own story fits as well.
    if quota_blocks(api, 1 if story else 2):
        return {'status': QUOTA_FULL}
    post["published_at"] = at.isoformat()
    if immediate:
        post["immediate"] = True
    with store.db:
        changed = store.db.execute("UPDATE posts SET status='publishing',payload=? WHERE id=? AND status='prepared'", (json.dumps(post, ensure_ascii=False), post["id"]))
    if changed.rowcount != 1:
        return {"status": "already_claimed"}
    def uncertain(code):
        post["delivery_error"] = code
        with store.db:
            store.db.execute("UPDATE posts SET status='uncertain',payload=? WHERE id=?", (json.dumps(post, ensure_ascii=False), post["id"]))

    def released():
        # Meta named its daily limit: nothing was published, so the card goes
        # back to the queue. Every other failure keeps the claim closed.
        waiting = {k: v for k, v in post.items() if k not in ('published_at', 'immediate', 'delivery_error')}
        with store.db:
            store.db.execute("UPDATE posts SET status='prepared',container_id=NULL,payload=? WHERE id=? AND status='publishing' AND media_id IS NULL",
                             (json.dumps(waiting, ensure_ascii=False), post['id']))
        if checkpoint:
            checkpoint()
        return {'status': QUOTA_FULL}

    def saved_before_publish():
        # A checkpoint that fails here stops the run before media_publish, so
        # the claim is known unsent. It keeps its slot and is never resent.
        if checkpoint:
            try:
                checkpoint()
            except Exception:
                uncertain(UNSAVED)
                raise

    # Ephemeral runners must remotely persist the claim BEFORE contacting Meta.
    # If the runner then dies, the next run sees 'publishing' and cannot resend.
    saved_before_publish()
    try:
        container = api.container(urls, post["caption"], story, ai_generated=ai_generated(post))
        with store.db:
            store.db.execute("UPDATE posts SET container_id=? WHERE id=?", (container, post["id"]))
    except (requests.RequestException, RuntimeError, KeyError, ValueError) as exc:
        if quota_refused(exc):
            return released()
        uncertain(delivery_error(exc))
        if checkpoint:
            checkpoint()
        return {"status": "uncertain", "post_id": post["id"]}
    saved_before_publish()
    try:
        api.wait(container)
        # Crash/timeout after this POST might mean success. Never resend automatically.
        result = api.call(f"{api.account}/media_publish", creation_id=container)
        with store.db:
            store.db.execute("UPDATE posts SET status='published',media_id=? WHERE id=?", (result["id"], post["id"]))
    except (requests.RequestException, RuntimeError, KeyError, ValueError) as exc:
        if quota_refused(exc):
            return released()
        uncertain(delivery_error(exc))
        if checkpoint:
            checkpoint()
        return {"status": "uncertain", "post_id": post["id"]}
    if checkpoint:
        checkpoint()
    return {"status": "published", "post_id": post["id"]}


UNSAVED = 'state_unsaved'
EXPIRED = 'container_expired'
SETTLE_AFTER = timedelta(hours=25)


def settle_expired(store: Store, api, at: datetime) -> int:
    """Close claims whose Meta container expired without being published.

    Meta expires a container 24 hours after creation unless media_publish
    used it, so EXPIRED proves the post never went out. Only a status GET is
    made; the claim keeps its slot and is never resent. 4 Nov 2026: state
    pushes failed for two hours, once between container and media_publish.
    """
    import json
    settled = 0
    for post in store.posts():
        if post['status'] not in ('publishing', 'uncertain') or not post.get('container_id') or post.get('media_id'):
            continue
        if post.get('delivery_error') in (UNSAVED, EXPIRED):
            continue
        stamp = parse_date(post.get('published_at'))
        if not stamp or at - stamp < SETTLE_AFTER:
            continue
        try:
            value = api.call(post['container_id'], 'GET', fields='status_code')
        except (requests.RequestException, RuntimeError, ValueError):
            continue
        if not isinstance(value, dict) or value.get('status_code') != 'EXPIRED':
            continue
        payload = {k: v for k, v in post.items() if k not in ('status', 'container_id', 'media_id')}
        payload['delivery_error'] = EXPIRED
        with store.db:
            changed = store.db.execute("UPDATE posts SET status='uncertain',payload=? WHERE id=? AND media_id IS NULL AND status IN ('publishing','uncertain')",
                                       (json.dumps(payload, ensure_ascii=False), post['id']))
        settled += changed.rowcount
    return settled


def edition_ready(store, post, site_url, assets, api, require_visual_review) -> bool:
    media = assets.get(post['id'], {}).get('feed', [])
    if not media or not (require_visual_review or isinstance(api, Instagram)):
        return bool(media)
    from .visual_gate import deployed
    return deployed(store, post, site_url, media, session=api.session) is None


def publish_requested(store: Store, at: datetime, site_url: str, assets: dict[str, dict], target_id: str,
                      adapter=None, checkpoint=None, *, require_visual_review=False) -> dict:
    """One explicitly requested parent and first story, within the daily budget.

    May precede its scheduled window; never chooses another item, bypasses
    freshness/repeat/media checks, or replays an uncertain publication.
    """
    from .domain import TZ
    from .schedule import prepare
    if not isinstance(target_id, str) or not re.fullmatch(r'[a-f0-9]{24}', target_id):
        raise ValueError('Invalid requested post identity')
    api = adapter or Instagram()
    if not api.enabled():
        return {'status': 'disabled'}
    at = at.astimezone(TZ)
    prepare(store, at, refresh_digests=False)
    parent = next((p for p in store.posts() if p['id'] == target_id and not p.get('publish_format')), None)
    if not parent:
        return {'status': 'empty'}
    if parent['status'] in ('publishing', 'uncertain'):
        return {'status': 'awaiting_resolution'}
    if parent['status'] == 'published':
        if not at - timedelta(hours=1) <= parse_date(parent['published_at']) <= at:
            return {'status': 'already_published'}
        feed = {'status': 'already_published'}
    else:
        if parent['status'] != 'prepared':
            return {'status': 'blocked_source'}
        today = [p for p in store.posts() if not p.get('publish_format') and
                 p['status'] in ('published', 'publishing', 'uncertain') and p.get('published_at') and
                 parse_date(p['published_at']).astimezone(TZ).date() == at.date()]
        if daily_limit_reason(store, at, parent):
            return {'status': 'daily_limit'}
        feed = publish_one(store, at, site_url, assets, adapter=api, checkpoint=checkpoint,
                           target_id=target_id, requested=True, require_visual_review=require_visual_review)
        if feed['status'] != 'published':
            return {'status': feed['status']}
    child_id = digest(target_id + ':story:0')
    child = next((p for p in store.posts() if p['id'] == child_id), None)
    if child and child['status'] in ('published', 'publishing', 'uncertain'):
        return {'status': 'complete' if child['status'] == 'published' else 'awaiting_resolution',
                'feed': feed['status'], 'story': child['status']}
    story = publish_one(store, at, site_url, assets, story=True, adapter=api, checkpoint=checkpoint,
                        target_id=child_id, paired_story=True, requested=True, require_visual_review=require_visual_review)
    return {'status': 'complete' if story['status'] == 'published' else 'story_pending',
            'feed': feed['status'], 'story': story['status']}


def immediate_parents(store: Store, at: datetime, skip=()) -> list[dict]:
    """Prepared feed posts of current news this factory has just found, oldest first."""
    items = {i['id']: i for i in store.items('news')}
    ready = [p for p in store.posts() if p['status'] == 'prepared' and not p.get('publish_format')
             and p.get('kind') == 'news' and p['id'] not in skip
             and p.get('item_id') in items and immediate_news_item(items[p['item_id']], at)]
    return sorted(ready, key=lambda p: (items[p['item_id']]['published_at'], p['id']))


def publish_immediate(store: Store, at: datetime, site_url: str, assets: dict[str, dict], adapter=None, checkpoint=None,
                      *, require_visual_review: bool = False, clock=None, pause=None) -> dict:
    """Owner decision, 14 Nov 2026: current news goes out in the run that finds it.

    Each article is published with its own story, one after another, with a
    short gap between pairs. Every source, visual, repeat and media check of
    a normal publication still applies; a post that fails one stays waiting.
    An uncertain delivery stops the run, as it does for any publication.
    """
    from .domain import TZ
    api = adapter or Instagram()
    if not api.enabled():
        return {'status': 'disabled', 'published': 0}
    clock = clock or (lambda: datetime.now(TZ))
    pause = pause or time.sleep
    current, tried, published, status, gap = at.astimezone(TZ), set(), 0, 'empty', False
    while published < IMMEDIATE_PER_RUN:
        waiting = immediate_parents(store, current, tried)
        if not waiting:
            break
        if gap:
            pause(IMMEDIATE_GAP_SECONDS)
            current, gap = clock().astimezone(TZ), False
            continue
        post = waiting[0]
        tried.add(post['id'])
        feed = publish_one(store, current, site_url, assets, adapter=api, checkpoint=checkpoint, target_id=post['id'],
                           requested=True, immediate=True, require_visual_review=require_visual_review)
        if feed['status'] in ('uncertain', 'already_claimed'):
            return {'status': feed['status'], 'published': published}
        if feed['status'] == QUOTA_FULL:
            # No other article fits either; all of them wait for a later run.
            return {'status': status if published else QUOTA_FULL, 'published': published}
        if feed['status'] != 'published':
            status = status if published else feed['status']
            continue
        published, status, gap = published + 1, 'published', True
        story = publish_one(store, current, site_url, assets, story=True, adapter=api, checkpoint=checkpoint,
                            target_id=digest(post['id'] + ':story:0'), paired_story=True, requested=True,
                            immediate=True, require_visual_review=require_visual_review)
        if story['status'] == 'uncertain':
            return {'status': 'uncertain', 'published': published}
    return {'status': status, 'published': published}


def publish_automatic(store: Store, at: datetime, site_url: str, assets: dict[str, dict], adapter=None, checkpoint=None, *, require_visual_review: bool = False, clock=None, pause=None) -> dict:
    """Current news at once (from 15 Nov 2026), then the timetabled pair.

    A completed/uncertain claim consumes its slot, including across runner
    restarts. Delays beyond one hour never dump the old queue.
    """
    from .domain import TZ
    api = adapter or Instagram()
    if not api.enabled():
        return {'status':'disabled'}
    at = at.astimezone(TZ)
    immediate = None
    if caps_lifted(at):
        immediate = publish_immediate(store, at, site_url, assets, adapter=api, checkpoint=checkpoint,
                                      require_visual_review=require_visual_review, clock=clock, pause=pause)
    result = publish_timetabled(store, at, site_url, assets, api, checkpoint, require_visual_review)
    if immediate is not None:
        result['immediate'] = immediate['status']
    return result


def publish_timetabled(store: Store, at: datetime, site_url: str, assets: dict[str, dict], api, checkpoint, require_visual_review) -> dict:
    """Events, digests and older news in the owner's timetable windows."""
    from .domain import TZ
    from .schedule import SLOTS, prepare
    window = dispatch_window(at, SLOTS)
    if window is None:
        return {'status':'outside_window'}
    slot, end, evening_only = window
    prepare(store, at, refresh_digests=False)
    # Posts published at once never occupy a timetable window.
    claims = [p for p in store.posts() if not p.get('publish_format') and not p.get('immediate')
              and p['status'] in ('published','publishing','uncertain') and p.get('published_at')]
    today = [p for p in claims if parse_date(p['published_at']).astimezone(TZ).date() == at.date()]
    in_slot = [p for p in claims if slot <= parse_date(p['published_at']).astimezone(TZ) < end]
    parent = None
    if in_slot:
        parent = sorted(in_slot, key=lambda p:p['published_at'])[-1]
        if parent['status'] != 'published':
            return {'status':'awaiting_resolution'}
        child = next((p for p in store.posts() if p['id'] == digest(parent['id'] + ':story:0')), None)
        # A complete third pair must not permanently occupy the last evening
        # window and hide a later fresh fourth. Cooldown is still checked below.
        if (len(today) == NEWS_DAILY_LIMIT and evening_window(at)
                and child and child['status'] == 'published'):
            parent = None
    if parent is None:
        covered = {p['item_id'] for p in today if p.get('item_id')}
        feed = publish_one(store, at, site_url, assets, adapter=api, checkpoint=checkpoint, exclude_event_ids=covered,
                           editorial=True, require_visual_review=require_visual_review, evening_only=evening_only)
        if feed['status'] != 'published':
            return {'status':feed['status']}
        parent = next(p for p in store.posts() if p['id'] == feed['post_id'])
    else:
        feed = {'status':'already_published','post_id':parent['id']}
    child_id = digest(parent['id'] + ':story:0')
    child = next((p for p in store.posts() if p['id'] == child_id), None)
    if child and child['status'] in ('published','publishing','uncertain'):
        return {'status':'complete' if child['status']=='published' else 'awaiting_resolution', 'feed':feed['status'], 'story':child['status']}
    story_result = publish_one(store, at, site_url, assets, story=True, adapter=api, checkpoint=checkpoint, target_id=child_id, paired_story=True, require_visual_review=require_visual_review)
    return {'status':'complete' if story_result['status']=='published' else 'story_pending', 'feed':feed['status'], 'story':story_result['status']}


def publish_outage_story(store: Store, at: datetime, site_url: str, assets: dict[str, dict], adapter=None, checkpoint=None, *, require_visual_review: bool = False) -> dict:
    """At most one power-cut story per run, beside the daily news pairs."""
    from .domain import TZ
    from .schedule import prepare
    api = adapter or Instagram()
    if not api.enabled():
        return {'status':'disabled'}
    at = at.astimezone(TZ)
    if not OUTAGE_STORY_HOURS[0] <= at.time().replace(tzinfo=None) < OUTAGE_STORY_HOURS[1]:
        return {'status':'outside_window'}
    prepare(store, at, refresh_digests=False)
    prepare_story_jobs(store, assets)
    prepare(store, at, refresh_digests=False)  # Newly created frames also need fresh source evidence.
    parents = outage_story_parents(store, at)
    if require_visual_review or isinstance(api, Instagram):
        from .visual_policy import image_reason
        parents = [p for p in parents if image_reason(p) is None]
    if not parents:
        # Owner, 24 Dec 2026: cut stories are off, so "nothing to publish" here
        # says so instead of reading as an empty queue.
        from . import publication_policy
        return {'status':'empty' if publication_policy.OUTAGE_STORIES_ENABLED else publication_policy.OUTAGE_DISABLED}
    return publish_one(store, at, site_url, assets, story=True, adapter=api, checkpoint=checkpoint,
                       target_id=digest(parents[0]['id'] + ':story:0'), require_visual_review=require_visual_review)


def prepare_story_jobs(store: Store, assets: dict[str, dict]):
    """Persist only the first matching news card; never build extra story frames."""
    import json
    parents = [p for p in store.posts() if not p.get("publish_format") and p["status"] in ("prepared", "published")]
    # A blocked parent can come back, so only a parent that is gone drops its story.
    valid_parents = {p["id"] for p in store.posts() if not p.get("publish_format") and p["status"] in ("prepared", "published", "blocked_source")}
    with store.db:
        for child in store.posts():
            if child.get("publish_format") == "story" and child["status"] in ("prepared", "blocked_source") and child.get("parent_post_id") not in valid_parents:
                store.db.execute("UPDATE posts SET status='superseded' WHERE id=?", (child["id"],))
    for parent in parents:
        for index, path in enumerate(assets.get(parent["id"], {}).get("story", [])[:1]):
            child = {**parent, "id": digest(parent["id"] + f":story:{index}"), "publish_format": "story",
                     "parent_post_id": parent["id"], "story_asset": path, "story_index": index,
                     "title": parent["title"] + f" · Story {index+1}"}
            # A future story can inherit an already-published feed caption.
            # Clean its own unclaimed copy without rewriting the parent claim.
            child['caption'] = generated_image_caption(child['caption'], bool(child.get('illustration_keys')))
            child.pop("published_at", None)
            store.queue(child)
            with store.db:
                # A story id never changes, so a story dropped while its parent
                # was blocked can only return here, before the parent is claimed.
                if parent["status"] == "prepared":
                    store.db.execute("UPDATE posts SET status='prepared' WHERE id=? AND status='superseded'", (child["id"],))
                store.db.execute("UPDATE posts SET payload=? WHERE id=? AND status='prepared'", (json.dumps(child, ensure_ascii=False), child["id"]))
