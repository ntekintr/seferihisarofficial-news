"""GET-only resolution of an uncertain Instagram story claim; it never publishes.

14 Dec 2026: Meta answered the 08:00 weather container request with an error
during a short Instagram API outage. The claim stayed 'uncertain' all day,
although no media_publish had been sent. A claim is resolved only from
evidence Meta returns to a GET:

* the claim's container reports PUBLISHED, and exactly one story of this
  account that the factory has no record of appeared within 30 minutes of the
  claim: it was published, under that media ID;
* the container reports ERROR or EXPIRED, which Meta never publishes: it was
  not published;
* no container was recorded (so media_publish was never called) and the
  account's current stories hold no unrecorded story since the claim: it was
  not published.

Anything else, including an unreadable answer, stays unknown. An unknown
claim is never sent again, so a story can never go out twice.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import requests

from .domain import parse_date

PUBLISHED, UNPUBLISHED, UNKNOWN = 'published', 'unpublished', 'unknown'
CONTAINER_STATES = {'EXPIRED', 'ERROR', 'FINISHED', 'IN_PROGRESS', 'PUBLISHED'}
STORY_LIMIT = 100
BEFORE_CLAIM = timedelta(minutes=5)
AFTER_CLAIM = timedelta(minutes=30)


class Unreadable(Exception):
    """A GET that cannot settle anything; never carries provider text."""


def _get(api, path, **fields):
    try:
        value = api.call(path, 'GET', **fields)
    except (requests.RequestException, RuntimeError, ValueError, KeyError, TypeError):
        raise Unreadable() from None
    if not isinstance(value, dict) or 'error' in value:
        raise Unreadable()
    return value


def container_state(api, container: str) -> str:
    state = _get(api, container, fields='status_code').get('status_code')
    if state not in CONTAINER_STATES:
        raise Unreadable()
    return state


def account_stories(api) -> list[tuple[str, datetime]]:
    """The account's current (24-hour) stories, complete or not at all."""
    value = _get(api, f'{api.account}/stories', fields='id,timestamp', limit=STORY_LIMIT)
    rows = value.get('data')
    paging = value.get('paging')
    if not isinstance(rows, list) or len(rows) >= STORY_LIMIT or (isinstance(paging, dict) and paging.get('next')):
        raise Unreadable()  # A partial list cannot prove that a story is absent.
    stories = []
    for row in rows:
        media = row.get('id') if isinstance(row, dict) else None
        stamp = parse_date(row.get('timestamp')) if isinstance(row, dict) and isinstance(row.get('timestamp'), str) else None
        if not isinstance(media, str) or not re.fullmatch(r'\d{1,32}', media) or not stamp:
            raise Unreadable()
        stories.append((media, stamp))
    return stories


def known_media_ids(store) -> set[str]:
    """Every Instagram media ID this factory has recorded as its own delivery."""
    known = {r['media_id'] for r in store.rows('SELECT media_id FROM posts WHERE media_id IS NOT NULL')}
    known |= {r['media_id'] for r in store.rows('SELECT media_id FROM weather_stories WHERE media_id IS NOT NULL')}
    known |= {r['media_id'] for r in store.rows('SELECT media_id FROM city_features WHERE media_id IS NOT NULL')}
    for row in store.rows('SELECT media_ids FROM pharmacy_stories'):
        try:
            values = json.loads(row['media_ids'] or '[]')
        except ValueError:
            values = []
        known |= {v for v in values if isinstance(v, str)} if isinstance(values, list) else set()
    return known


def resolve_story(api, container: str | None, claimed: datetime, known: set[str]) -> tuple[str, str | None]:
    """Return (outcome, media_id) for one story claim, using GET requests only."""
    try:
        stories = account_stories(api)
        unrecorded = [(media, stamp) for media, stamp in stories
                      if media not in known and stamp >= claimed - BEFORE_CLAIM]
        if container:
            state = container_state(api, container)
            if state == 'PUBLISHED':
                matches = [media for media, stamp in unrecorded if stamp <= claimed + AFTER_CLAIM]
                return PUBLISHED, (matches[0] if len(matches) == 1 else None)
            if state in ('ERROR', 'EXPIRED'):
                return UNPUBLISHED, None  # Meta never publishes such a container.
            return UNKNOWN, None
        # No recorded container: media_publish was never called for this claim.
        return (UNKNOWN, None) if unrecorded else (UNPUBLISHED, None)
    except Unreadable:
        return UNKNOWN, None
