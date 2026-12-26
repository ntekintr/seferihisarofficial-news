"""Growing waits for readers that keep timing out, and a collection time budget.

13 Dec 2026 health scan: eshot and izmir-tarim timed out in 100 of the last
100 runs, and five more readers (seferihisar-life, urla-ada-haber,
barbaros-oyuk, teos-kultur-sanat, sehayder) failed together in the same 46
runs. The same pages answer at once from a Turkish connection, so these hosts
refuse some or all GitHub cloud addresses. Nothing here tries to get around
that: there is no other address, proxy, header or client. A reader that keeps
failing is simply asked less often, so it stops costing every run up to half
a minute per request, and a run that is already slow skips such readers.

Only network failures (timeout, refused connection, DNS) back off. A refusal
(403), robots denial or parse failure is answered at once and keeps its own
code. The history comes from the bounded `runs` table; no new state is kept.
Standard library only.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

NETWORK_CODES = frozenset(('source_timeout', 'source_connection_failed', 'source_dns_failed'))
DEFERRED = 'source_deferred'
# Failed attempts in a row before the first wait. Short blips (one shared
# network hiccup) last one or two runs and never back off.
BACKOFF_AFTER = 3
# Runs skipped after n failures: 2, 4, then at most 8 (about 4-6 hours at the
# observed 30-45 minute research cadence).
MAX_WAIT_RUNS = 8
# Collection took 318-453 s in the 100 runs to 13 Dec 2026. Past this point a
# reader that failed in its last run waits for the next run, so the healthy
# readers and the rest of the research job are never pushed to the job limit.
COLLECT_BUDGET_SECONDS = 9 * 60


@dataclass(frozen=True)
class Backoff:
    failures: int = 0
    waited: int = 0
    max_wait: int = MAX_WAIT_RUNS

    @property
    def wait_runs(self) -> int:
        if self.failures < BACKOFF_AFTER:
            return 0
        return min(self.max_wait, 2 ** (self.failures - BACKOFF_AFTER + 1))

    @property
    def defer(self) -> bool:
        return self.waited < self.wait_runs


def history(store, limit: int = 100) -> list[dict[str, str]]:
    """Per finished run, newest first: source id -> error code."""
    rows = store.rows('SELECT errors FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT ?', (limit,))
    result = []
    for row in rows:
        try:
            errors = json.loads(row['errors'])
        except (TypeError, ValueError):
            errors = []
        codes = {}
        for error in errors if isinstance(errors, list) else []:
            if isinstance(error, dict) and isinstance(error.get('source_id'), str):
                codes.setdefault(error['source_id'], str(error.get('code')))
        result.append(codes)
    return result


def state(runs: list[dict[str, str]], source_id: str, max_wait: int = MAX_WAIT_RUNS) -> Backoff:
    failures = waited = 0
    for codes in runs:
        code = codes.get(source_id)
        if code in NETWORK_CODES:
            failures += 1
        elif code == DEFERRED:
            if not failures:
                waited += 1
        else:
            # A success, or a different kind of answer, ends the streak.
            break
    return Backoff(failures, waited, max_wait)


def plan(store, sources) -> dict[str, Backoff]:
    runs = history(store)
    return {source['id']: state(runs, source['id'], wait_limit(source)) for source in sources}


def wait_limit(source) -> int:
    """A reviewed reader that only fails on some runs is not left waiting for hours.

    26 Dec 2026: SeferihisarLife, the most productive local paper, failed in 41
    of 100 runs, 14 of them only because it was still waiting. Its host answers
    some cloud runs and not others, so the next ordinary run is a fair read.
    It is still asked once per run at most; nothing is retried or disguised.
    """
    value = source.get('max_wait_runs')
    return value if type(value) is int and 0 <= value <= MAX_WAIT_RUNS else MAX_WAIT_RUNS


def skip(backoff: Backoff | None, elapsed_seconds: float) -> bool:
    """Whether this run should leave the reader for a later run."""
    if not backoff or not backoff.failures:
        return False
    return backoff.defer or elapsed_seconds >= COLLECT_BUDGET_SECONDS


def unreadable(store, sources, at, days: int = 2) -> list[dict]:
    """Readers with no successful read for `days` days, for the panel.

    Only evidence inside the bounded run history counts: a reader is listed
    when the retained runs reach back `days` days and every run in that span
    recorded a failure for it. A known cloud block or an alternative reader
    is shown with it; neither is bypassed or treated as fixed.
    """
    from datetime import timedelta
    from .domain import parse_date
    rows = store.rows('SELECT started_at,errors FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 100')
    if not rows:
        return []
    cutoff = at - timedelta(days=days)
    oldest = parse_date(rows[-1]['started_at'])
    if not oldest or oldest > cutoff:
        return []
    window = [row for row in rows if (stamp := parse_date(row['started_at'])) and stamp >= cutoff]
    runs = history(store)[:len(window)]
    result = []
    for source in sources:
        if not source.get('enabled') or not window:
            continue
        codes = [r.get(source['id']) for r in runs]
        if all(codes):
            real = [c for c in codes if c != DEFERRED]
            result.append({'source_id': source['id'], 'days': days,
                           'code': max(set(real), key=real.count) if real else DEFERRED,
                           'cloud_blocked': bool(source.get('cloud_blocked')),
                           'acknowledged': bool(source.get('quiet_acknowledged') or source.get('cloud_blocked')),
                           'alternatives': [a for a in source.get('alternative_sources', []) if isinstance(a, str)]})
    return result
