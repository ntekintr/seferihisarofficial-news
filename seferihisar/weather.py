"""MGM district forecast and one independent Instagram story per Turkish morning."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import requests

from .domain import TZ, now, parse_date
from .weather_data import PUBLISH_END_HOUR, PUBLISH_START_HOUR, BACKUP_SOURCE, SITE, SOURCE, asset_id, fresh, validate_forecast
from .weather_copy import VERSION as DISPLAY_VERSION, WeatherTextError, display_condition, reviewed
from .brand import VERSION as BRAND_VERSION


class ForecastError(ValueError):
    """Controlled diagnostics, without retaining source HTML or provider errors."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def parse_forecast(html, at):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html,'html.parser')
    values = {}
    for label,key in (('Başlangıç','period_start'),('Bitiş','period_end')):
        matches = soup.find_all(string=lambda t: t and t.strip() == label)
        stamps = []
        for match in matches:
            row = match.find_parent('tr')
            cells = row.find_all(['td','th'],recursive=False) if row else []
            if len(cells) >= 2:
                raw = cells[1].get_text(' ',strip=True)
                if m := re.fullmatch(r':?\s*(\d{2}\.\d{2}\.\d{4}-\d{2}:\d{2})',raw):
                    stamps.append(datetime.strptime(m[1],'%d.%m.%Y-%H:%M').replace(tzinfo=TZ))
        if len(stamps) != 1:
            raise ForecastError('forecast_period_missing')
        values[key] = stamps[0].isoformat()
    rows = []
    for row in soup.select('tr'):
        cells = row.find_all(['th','td'],recursive=False)
        if len(cells) == 4 and cells[0].get_text(' ',strip=True) == 'Seferihisar':
            rows.append([c.get_text(' ',strip=True) for c in cells])
    if len(rows) != 1:
        raise ForecastError('forecast_district_missing')
    _,condition,low,high = rows[0]
    # MGM's daytime bulletin leaves the overnight minimum cell empty. Retain
    # that absence explicitly; never borrow yesterday's or another district's.
    temperatures = []
    for raw in (low, high):
        if not raw:
            temperatures.append(None)
        elif re.fullmatch(r'-?\d{1,2}', raw):
            temperatures.append(int(raw))
        else:
            raise ForecastError('forecast_temperature_missing')
    if temperatures == [None, None]:
        raise ForecastError('forecast_temperature_missing')
    result = {'date':at.astimezone(TZ).date().isoformat(),'place':'Seferihisar','condition':condition,
              'low':temperatures[0],'high':temperatures[1],**values,'fetched_at':at.isoformat(),'source_url':SOURCE,
              'display_version':DISPLAY_VERSION,'brand_version':BRAND_VERSION}
    validate_forecast(result)
    display_condition(result)
    from .security import assert_no_secrets
    assert_no_secrets(result)
    return result


# The source did not answer; it said nothing about the forecast already read.
# TLS, robots and unreadable/changed bulletins are not in this set: they block.
UNANSWERED = frozenset(('source_timeout','source_connection_failed','source_http_error','source_unavailable'))
MORNING_HOUR = 6


def still_valid(payload, at):
    """Today's reviewed forecast, read today, inside MGM's own validity period."""
    try:
        forecast = json.loads(payload)
        return reviewed(forecast) and fresh(forecast,at)
    except (ValueError,TypeError,KeyError):
        return False


def backup_payload(backup, day):
    """The second source's card for this morning, or None; it never raises."""
    if backup is None:
        return None
    from .weather_backup import read_backup
    from .weather_render import condition_layout
    try:
        forecast = read_backup(backup,now)
        if forecast['date'] != day:
            return None
        condition_layout(forecast)
        return json.dumps(forecast,ensure_ascii=False)
    except (requests.RequestException,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return None


def refresh_weather(store, at, fetcher=None, backup=None):
    """Read today's forecast from midnight until the late window closes.

    27 Dec 2026: a forecast read at 06:29 and valid until 18:00 was thrown away
    because later checks timed out, and no story went out. A check without an
    answer now keeps a still-valid card; the night runs give MGM's short
    outages several more chances before 08:00. 28 Dec 2026: MGM stayed silent
    for a second morning, so `backup` (weather_backup) supplies the card when
    MGM has none; `last_result` keeps MGM's own reason, and a later MGM answer wins.
    """
    at = at.astimezone(TZ)
    # A recorded claim below still stops every further source request for the day.
    if at.hour >= PUBLISH_END_HOUR:
        return
    day = at.date().isoformat()
    old = store.rows('SELECT * FROM weather_stories WHERE day=?',(day,))
    if old and old[0]['status'] in ('publishing','published','uncertain'):
        return  # A publication claim is immutable, even if the forecast changes.
    if (old and old[0]['status'] == 'prepared' and old[0]['forecast']
            and reviewed(json.loads(old[0]['forecast']))
            and datetime.fromisoformat(old[0]['checked_at']) > at-timedelta(minutes=15)):
        return
    valid = bool(old and old[0]['status'] == 'prepared' and old[0]['forecast'] and still_valid(old[0]['forecast'],at))
    if valid and at.hour < MORNING_HOUR:
        return  # One good night read is enough; morning runs look for a newer bulletin.
    try:
        if fetcher is None:
            from .collect import Fetcher
            fetcher = Fetcher([{'url':SOURCE,'enabled':True}])
        html,_ = fetcher.get(SOURCE)
        # Freshness is measured after fetching, not from the earlier research start.
        forecast = parse_forecast(html,now())
        if forecast['date'] != day:
            raise ValueError('Research crossed a local day boundary')
        payload = json.dumps(forecast,ensure_ascii=False)
        status,result = 'prepared','prepared'
    except (requests.RequestException,ValueError,TypeError,KeyError) as exc:
        payload = old[0]['forecast'] if old else None
        status, result = 'blocked', weather_error_code(exc)
        if at.hour < MORNING_HOUR:
            return  # A night miss is not the morning's result; the next run asks again.
        if valid and (result in UNANSWERED or json.loads(old[0]['forecast'])['source_url'] == BACKUP_SOURCE):
            # Keep the card and its last successful check time; show only the reason.
            with store.db:
                store.db.execute("UPDATE weather_stories SET last_result=? WHERE day=? AND status='prepared'",(result,day))
            return
        if replacement := backup_payload(backup,day):
            payload,status = replacement,'prepared'
    with store.db:
        store.db.execute('INSERT INTO weather_stories(day,forecast,status,checked_at,last_result) VALUES(?,?,?,?,?) '
                         'ON CONFLICT(day) DO UPDATE SET forecast=excluded.forecast,status=excluded.status,checked_at=excluded.checked_at,last_result=excluded.last_result '
                         "WHERE weather_stories.status IN ('prepared','blocked')",(day,payload,status,now().isoformat(),result))


def weather_error_code(exc):
    if isinstance(exc, WeatherTextError):
        return 'forecast_text_unreadable'
    if isinstance(exc, ForecastError):
        return exc.code
    if isinstance(exc, requests.exceptions.SSLError):
        return 'source_tls_failed'
    if isinstance(exc, requests.Timeout):
        return 'source_timeout'
    if isinstance(exc, requests.HTTPError):
        return 'source_http_error'
    if isinstance(exc, requests.ConnectionError):
        return 'source_connection_failed'
    if isinstance(exc, requests.RequestException):
        return 'source_unavailable'
    if isinstance(exc, ValueError) and str(exc) == 'robots.txt disallows this path':
        return 'source_robots_denied'
    return 'forecast_invalid'


def export_weather(store,public_dir,at):
    rows = store.rows('SELECT * FROM weather_stories WHERE day=?',(at.astimezone(TZ).date().isoformat(),))
    if not rows:
        return None
    row = rows[0]
    result = {'day':row['day'],'status':row['status'],'last_result':row['last_result'],
              'checked_at':row['checked_at'],'target_time':'08:00','timezone':'Europe/Istanbul',
              # A prepared row may keep an earlier, proven-unpublished claim time as its retry marker.
              'published_at':row['published_at'] if row['status'] not in ('prepared','blocked') else None}
    if row['forecast']:
        forecast = json.loads(row['forecast'])
        from .weather_render import render_weather
        result['forecast'] = forecast
        if row['status'] == 'blocked' and not reviewed(forecast):
            return result  # Preserve a real source failure; no stale preview.
        try:
            if row['status'] in ('prepared', 'blocked') and not reviewed(forecast):
                raise ForecastError('forecast_text_review_required')
            description = display_condition(forecast)
            asset = render_weather(forecast,public_dir)
            result.update(display_condition=description,asset_id=asset_id(forecast),asset=asset)
        except (WeatherTextError, ForecastError) as exc:
            if row['status'] not in ('prepared', 'blocked'):
                raise  # Never rewrite a frozen claim or its media to fix copy.
            reason = weather_error_code(exc)
            with store.db:
                store.db.execute("UPDATE weather_stories SET status='blocked',last_result=? WHERE day=? AND status IN ('prepared','blocked')",
                                 (reason,row['day']))
            result.update(status='blocked',last_result=reason)
    return result


@dataclass(frozen=True)
class _ReadyWeather:
    day: str
    forecast_json: str
    url: str


def _weather_readiness(store,at,site_url,api):
    """Check validity at the supplied time without a claim or any Meta request."""
    if not api.enabled():
        return {'status':'disabled'}
    day = at.date().isoformat()
    rows = store.rows('SELECT * FROM weather_stories WHERE day=?',(day,))
    if not rows:
        return {'status':'not_ready'}
    row = rows[0]
    if row['status'] == 'published':
        return {'status':'already_published'}
    if row['status'] in ('publishing','uncertain'):
        return {'status':'awaiting_resolution'}
    if row['status'] != 'prepared' or not row['forecast']:
        return {'status': row['last_result'] if row['status'] == 'blocked' and row['last_result'] not in ('outside_window','prepared') else 'source_unavailable'}
    forecast = json.loads(row['forecast'])
    if not reviewed(forecast):
        return {'status':'forecast_text_review_required'}
    try:
        from .weather_render import condition_layout
        condition_layout(forecast)
    except WeatherTextError:
        return {'status':'forecast_text_unreadable'}
    if not fresh(forecast,at):
        return {'status':'forecast_stale'}
    if site_url.rstrip('/') != SITE:
        raise ValueError('Unexpected weather media site')
    try:
        response = api.session.get(SITE+'/data.json',timeout=(8,20),allow_redirects=False)
        response.raise_for_status()
        if not 200 <= response.status_code < 300 or len(response.content) > 2_000_000:
            return {'status':'media_not_deployed'}
        snapshot = response.json()
        deployed = snapshot.get('weather_story') or {}
        expected = f'media/{asset_id(forecast)}/story-1.jpg'
        if (snapshot.get('demo') is not False or deployed.get('forecast') != forecast
                or deployed.get('display_condition') != display_condition(forecast)
                or deployed.get('asset') != expected or deployed.get('asset_id') != asset_id(forecast)):
            return {'status':'media_not_deployed'}
        url = SITE+'/'+expected
        head = api.session.head(url,timeout=15,allow_redirects=False)
        if head.status_code != 200 or not head.headers.get('Content-Type','').startswith('image/jpeg'):
            return {'status':'media_not_deployed'}
    except (requests.RequestException,ValueError,KeyError,TypeError):
        return {'status':'media_not_deployed'}
    return _ReadyWeather(day,row['forecast'],url)


def publish_weather(store,at,site_url,adapter=None,checkpoint=None):
    at = at.astimezone(TZ)
    # 08:00 target; when GitHub dropped the morning runs, the same day may still
    # publish once until 11:59. No old-day replay, feed, or news-slot consumption.
    if not PUBLISH_START_HOUR <= at.hour < PUBLISH_END_HOUR:
        return {'status':'outside_window'}
    from .instagram import Instagram, meta_error
    api = adapter or Instagram()
    if api.enabled():
        resolved = resolve_weather(store,at,api,checkpoint)
        if resolved is not None:
            return resolved
    ready = _weather_readiness(store,at,site_url,api)
    if not isinstance(ready,_ReadyWeather):
        return ready
    day,url = ready.day,ready.url
    with store.db:
        # SET expressions read the old row: a claim time kept on a prepared row
        # marks the one retry left after a claim proven unpublished.
        changed = store.db.execute("UPDATE weather_stories SET status='publishing',published_at=?,"
                                   "last_result=CASE WHEN published_at IS NULL THEN 'awaiting_resolution' ELSE 'retry_claimed' END "
                                   "WHERE day=? AND status='prepared' AND forecast=?",(at.isoformat(),day,ready.forecast_json))
    if changed.rowcount != 1:
        return {'status':'awaiting_resolution'}
    if checkpoint:
        checkpoint()  # Durable claim before any Meta mutation.
    stage = 'container'
    try:
        container = api.container([url],'',True)
        with store.db:
            store.db.execute('UPDATE weather_stories SET container_id=? WHERE day=?',(container,day))
        if checkpoint:
            checkpoint()
        stage = 'wait'
        api.wait(container)
        stage = 'media_publish'
        media = api.call(f'{api.account}/media_publish',creation_id=container)['id']
        if not isinstance(media,str) or not re.fullmatch(r'\d{1,32}',media):
            raise ValueError('Invalid media identity')
        with store.db:
            store.db.execute("UPDATE weather_stories SET status='published',media_id=?,last_result='published' WHERE day=?",(media,day))
        if checkpoint:
            checkpoint()
        return {'status':'published'}
    except (requests.RequestException,RuntimeError,KeyError,ValueError) as exc:
        with store.db:
            store.db.execute("UPDATE weather_stories SET status='uncertain',"
                             "last_result=CASE WHEN last_result='retry_claimed' THEN 'retry_uncertain' ELSE 'uncertain' END WHERE day=?",(day,))
        if checkpoint:
            checkpoint()
        # Stage, short code and Meta's numeric code/subcode only: no body, URL or token.
        return {'status':'uncertain','stage':stage,**meta_error(exc)}


RESOLVE_AFTER = timedelta(minutes=15)
RETRIED = ('retry_claimed','retry_uncertain')
SETTLED = ('not_published','container_published')


def resolve_weather(store,at,api,checkpoint=None):
    """Settle today's uncertain claim from GET evidence; None lets publication continue.

    Proven published: recorded with its media ID. Proven unpublished: the card
    returns to 'prepared' once, keeping its claim time as the retry marker, so
    research refreshes it and this or a later run in the 08:00-11:59 window
    claims it again. A second unpublished claim, or no proof, is never resent.
    """
    day = at.date().isoformat()
    rows = store.rows('SELECT * FROM weather_stories WHERE day=?',(day,))
    if not rows or rows[0]['status'] not in ('publishing','uncertain'):
        return None
    row = rows[0]
    claimed = parse_date(row['published_at'])
    if row['last_result'] in SETTLED or not claimed or at-claimed < RESOLVE_AFTER:
        return {'status':'awaiting_resolution'}
    from .story_resolution import PUBLISHED, UNPUBLISHED, known_media_ids, resolve_story
    outcome,media = resolve_story(api,row['container_id'],claimed,known_media_ids(store))
    open_claim = "WHERE day=? AND status IN ('publishing','uncertain') AND media_id IS NULL"
    if outcome == PUBLISHED:
        with store.db:
            if media:
                store.db.execute("UPDATE weather_stories SET status='published',media_id=?,last_result='published' "+open_claim,(media,day))
            else:
                store.db.execute("UPDATE weather_stories SET last_result='container_published' "+open_claim,(day,))
        if checkpoint:
            checkpoint()
        return {'status':'already_published' if media else 'awaiting_resolution','resolved':'published'}
    if outcome != UNPUBLISHED:
        return {'status':'awaiting_resolution'}
    if row['last_result'] in RETRIED:
        with store.db:
            store.db.execute("UPDATE weather_stories SET last_result='not_published' "+open_claim,(day,))
        if checkpoint:
            checkpoint()
        return {'status':'not_published','resolved':'unpublished'}
    with store.db:
        store.db.execute("UPDATE weather_stories SET status='prepared',container_id=NULL,last_result='retry_ready' "+open_claim,(day,))
    if checkpoint:
        checkpoint()  # Durable before the single retry claim below.
    return None


def run_weather(store,site_url,adapter=None,checkpoint=None,*,wait_for_morning=False,clock=None,sleeper=None):
    """Keep an already-ready cloud job until 08:00; never wait more than 25 minutes.

    The workflow retains the shared production lock while waiting. Missing,
    stale or undeployed forecasts release it immediately for normal research.
    All readiness checks run again after waiting, before the durable claim.
    """
    clock,sleeper = clock or now,sleeper or time.sleep
    at = clock().astimezone(TZ)
    target = at.replace(hour=8,minute=0,second=0,microsecond=0)
    start = target-timedelta(minutes=25)
    if not wait_for_morning or not start <= at < target:
        return publish_weather(store,at,site_url,adapter,checkpoint)
    from .instagram import Instagram
    api = adapter or Instagram()
    ready = _weather_readiness(store,target,site_url,api)
    if not isinstance(ready,_ReadyWeather):
        return ready
    remaining = 25*60
    while True:
        at = clock().astimezone(TZ)
        # A waiting job only completes the 08:00 hour; a stalled wake-up exits
        # and leaves any late recovery to a fresh triggered run.
        if at.date() != target.date() or at < start or at >= target+timedelta(hours=1):
            return {'status':'outside_window'}
        if at >= target:
            break
        if remaining <= 0:
            return {'status':'outside_window'}
        seconds = min(30,(target-at).total_seconds(),remaining)
        sleeper(seconds)
        remaining -= seconds
    return publish_weather(store,at,site_url,api,checkpoint)


def record_result(store, day, result):
    # A delayed scheduled run must not erase the actual morning failure.
    if result['status'] == 'outside_window':
        return
    with store.db:
        store.db.execute("UPDATE weather_stories SET last_result=? WHERE day=? AND status IN ('prepared','blocked')",(result['status'],day))


def main():
    import argparse
    import os
    from .store import Store
    from .state_git import persist
    parser = argparse.ArgumentParser()
    parser.add_argument('--wait-for-morning',action='store_true',help='Wait from 07:35–07:59 only when the deployed forecast is ready for 08:00.')
    args = parser.parse_args()
    store = Store('state/platform.sqlite')
    try:
        result = run_weather(store,os.getenv('SITE_URL',''),wait_for_morning=args.wait_for_morning,
                                 checkpoint=(lambda:persist(store.path)) if os.getenv('STATE_GIT_CHECKPOINT') == 'true' else None)
        # Retain only the controlled result, even when no claim was made.
        day = now().date().isoformat()
        record_result(store,day,result)
        if target := os.getenv('GITHUB_STEP_SUMMARY'):
            with Path(target).open('a',encoding='utf-8') as out:
                out.write('### Günlük hava durumu story\n\n'+json.dumps(result)+'\n\nHazır kartla 07:35–07:59 erken bekleme; 08:00 Türkiye saati hedeflenir. Gecikme yedeği yalnız aynı gün 08:00–11:59; günde bir story.\n')
        print(json.dumps(result))
        # A card still deploying is retried by the next run in the window; a day
        # that ends unpublished is reported once by ops_watch (weather_missing).
        if result['status'] not in ('published','already_published','outside_window','media_not_deployed'):
            raise SystemExit(1)
    finally:
        store.close()


if __name__ == '__main__':
    main()
