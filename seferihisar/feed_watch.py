"""Is the Instagram page itself still posting? Reads the durable state, never writes it.

Owner, 25 Dec 2026: when a page has not posted for a few hours in the day,
find out why without being asked. Runs were green while one page stayed silent
for four days, so this looks at real deliveries instead of finished jobs. It
runs on GitHub and does not need the office computer.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from datetime import datetime, time, timedelta
from pathlib import Path

from .domain import TZ, now, parse_date
from .operations import FAILURES, STATUSES
from .ops_watch import REPO, Github
from .publication_policy import story_only
from .state_git import BRANCH, git, retried
from .visual_policy import image_reason

MARKER = '<!-- seferihisar-feed-watch:v1 -->'
TITLE = 'SeferihisarOfficial: sayfada paylaşım durdu'
OWNER = 'ntekintr'
# Only these local hours count as silence; a quiet night is not an incident.
DAY = (9, 22)
# A card with a valid photograph should have gone out long before this.
STUCK_HOURS = 4
# Every timetable window lasts an hour, so a card due this long had its chance.
# One refused attempt may be waiting for a deploy; two in this span are not.
WAITED_HOURS = 2
# Silence without a proven cause is not always a fault; a whole day is reported.
QUIET_HOURS = DAY[1] - DAY[0]
HISTORY = timedelta(days=14)
REASONS = {
    'feed_stuck': 'Hazır haber var ama yayınlanamıyor. Bu bir arızadır.',
    'feed_quiet_day': 'Bir tam gündür yeni gönderi yok. Haber gelmemiş veya fotoğraf okunamıyor olabilir.',
}


def daytime_hours(start, end):
    """Hours between two moments that fall inside the posting day."""
    start, end = start.astimezone(TZ), end.astimezone(TZ)
    total, day = timedelta(), start.date()
    while day <= end.date():
        opens = max(start, datetime.combine(day, time(DAY[0]), TZ))
        closes = min(end, datetime.combine(day, time(DAY[1]), TZ))
        total += max(closes - opens, timedelta())
        day += timedelta(days=1)
    return total.total_seconds() / 3600


def last_feed(db, at):
    """Newest confirmed feed post. A story alone does not end the silence."""
    times = [parse_date(row[0]) for row in db.execute(
        "SELECT json_extract(payload,'$.published_at') FROM posts "
        "WHERE status='published' AND json_extract(payload,'$.publish_format') IS NULL")]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='office_posts'").fetchone():
        times += [parse_date(row[0]) for row in db.execute("SELECT claimed_at FROM office_posts WHERE status='published'")]
    return max((t for t in times if t and t <= at), default=None)


def waiting_cards(db, at):
    """Due feed cards, and those among them that carry an accepted photograph."""
    due = []
    for (payload,) in db.execute("SELECT payload FROM posts WHERE status='prepared'"):
        post = {**json.loads(payload), 'status': 'prepared'}
        stamps = [parse_date(post.get('due_at')), parse_date(post.get('created_at'))]
        ready = max((s for s in stamps if s), default=None)
        if ready and ready <= at and not post.get('publish_format') and not story_only(post):
            due.append((post, ready))
    return due, [(post, ready) for post, ready in due if image_reason(post) is None]


def attempts(db, at):
    """The newest automatic publication attempts and their fixed result codes."""
    found = []
    for checked, payload in db.execute("SELECT checked_at,result FROM publication_checks WHERE mode='automatic' ORDER BY id DESC LIMIT 30"):
        stamp, result = parse_date(checked), json.loads(payload)
        if stamp and stamp <= at:
            found.append((stamp, [c for c in (result.get(k) for k in ('immediate', 'status', 'feed')) if c in STATUSES]))
    return found


def evaluate(path, at):
    with closing(sqlite3.connect(f'file:{Path(path).resolve().as_posix()}?mode=ro', uri=True)) as db:
        last, tries = last_feed(db, at), attempts(db, at)
        due, photo = waiting_cards(db, at)
    silent = daytime_hours(max(last or at - HISTORY, at - HISTORY), at)
    waited = any(daytime_hours(max(ready, at - HISTORY), at) >= WAITED_HOURS for _, ready in photo)
    # A current article is tried at once, before its card is due (25 Dec: a day of
    # `visual_review_missing` while newer cards kept replacing the older ones).
    refused = sum(at - stamp <= timedelta(hours=WAITED_HOURS) and bool(FAILURES.intersection(codes)) for stamp, codes in tries)
    problem = ('feed_stuck' if silent >= STUCK_HOURS and (waited or refused >= 2) else
               'feed_quiet_day' if silent >= QUIET_HOURS else None)
    return {'problem': problem, 'last': last, 'silent_hours': round(silent, 1),
            'due': len(due), 'photo': len(photo), 'attempt': tries[0] if tries else None}


def describe(result, at):
    clock = lambda value: value.astimezone(TZ).strftime('%d.%m.%Y %H:%M')
    lines = [REASONS[result['problem']], '',
             '- Son akış gönderisi: ' + (clock(result['last']) if result['last'] else 'kayıtta yok'),
             f"- Sessizlik: {result['silent_hours']:g} gündüz saati ({DAY[0]:02d}.00–{DAY[1]}.00 arası sayılır)",
             f"- Sırada bekleyen haber: {result['due']}, fotoğraflı: {result['photo']}"]
    if result['attempt']:
        stamp, codes = result['attempt']
        lines.append('- Son yayın denemesi: ' + clock(stamp) + ', sonuç ' + (', '.join(f'`{c}`' for c in codes) or 'yok'))
    lines += ['', 'Kontrol: ' + clock(at)]
    return '\n'.join(lines)


def notify(api, result, at):
    """One issue per stop: opened, repeated at most once a day, closed on the next post.

    Kept apart from the general operations issue, whose routine source notes
    would hide it. Personal issues and pull requests are never touched.
    """
    problem = result['problem']
    if problem is not None and problem not in REASONS:
        raise ValueError('Unapproved incident code')
    rows = api.call('GET', 'issues', params={'state': 'open', 'per_page': 100, 'creator': 'github-actions[bot]'})
    current = next((r for r in rows if 'pull_request' not in r and MARKER in (r.get('body') or '')
                    and r.get('user', {}).get('login') == 'github-actions[bot]'), None)
    if result['silent_hours'] < STUCK_HOURS:
        if not current:
            return 'healthy'
        path = 'issues/' + str(current['number'])
        text = 'Sayfada paylaşım yeniden başladı. Son akış gönderisi: ' + result['last'].astimezone(TZ).strftime('%d.%m.%Y %H:%M')
        api.call('POST', path + '/comments', json={'body': text})
        api.call('PATCH', path, json={'state': 'closed'})
        return 'resolved'
    if not problem:
        # Only a new post ends an open alert; a changed queue does not.
        return 'unchanged' if current else 'healthy'
    # The day turns when posting hours open, so a reminder never arrives at midnight.
    day = (at.astimezone(TZ) - timedelta(hours=DAY[0])).date().isoformat()
    stamp = f'<!-- state:{problem}:{day} -->'
    if current and any(s in current['body'] for s in (stamp, f'<!-- state:feed_stuck:{day} -->')):
        return 'unchanged'
    text = describe(result, at)
    body = (MARKER + '\n' + stamp + '\n\n' + text + '\n\n[Yayın işleri](https://github.com/' + REPO + '/actions)\n\n'
            'Bu kontrol yalnız okur; paylaşım yapmaz ve kaydı değiştirmez.')
    if not current:
        api.call('POST', 'issues', json={'title': TITLE, 'body': body, 'assignees': [OWNER]})
        return 'opened'
    path = 'issues/' + str(current['number'])
    api.call('PATCH', path, json={'body': body})
    api.call('POST', path + '/comments', json={'body': text})
    return 'repeated'


def fetch_state(target):
    """Only the newest commit of the state branch; its history is not needed."""
    retried(git, 'fetch', '--no-tags', '--depth=1', 'origin', 'refs/heads/' + BRANCH)
    target.write_bytes(git('show', 'FETCH_HEAD:platform.sqlite'))


def main():
    import requests
    at = now()
    report = {'version': 'feed-watch-v1', 'checked_at': at.isoformat(), 'problem': None, 'notification': 'failed'}
    try:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'platform.sqlite'
            fetch_state(target)
            result = evaluate(target, at)
        report.update(problem=result['problem'], silent_hours=result['silent_hours'], due=result['due'], photo=result['photo'])
        report['notification'] = notify(Github(os.getenv('GITHUB_TOKEN', ''), requests.Session()), result, at)
    except (subprocess.CalledProcessError, sqlite3.Error, requests.RequestException, RuntimeError,
            OSError, ValueError, KeyError, TypeError) as error:
        report['error'] = type(error).__name__
    print(json.dumps(report))
    if report['notification'] == 'failed':
        # A blind watch must be visible: GitHub reports the failed job.
        raise SystemExit(1)


if __name__ == '__main__':
    main()
