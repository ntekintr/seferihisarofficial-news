"""Second public forecast source for mornings when MGM gives no usable bulletin.

27 and 28 Dec 2026: mgm.gov.tr did not answer either factory's cloud runs and
both pages missed the 08:00 weather story. MET Norway's Locationforecast is an
open, free, documented API (no key; CC BY 4.0, so its card names the source).
MGM stays first: this module is used only after MGM failed in the same run.

Only this morning's 06:00-18:00 hours of the place itself are read. A missing
hour, an unknown symbol or an old model run raises and no story is prepared.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta
import json
import math
import re

from .brand import VERSION as BRAND_VERSION
from .domain import TZ
from .weather_copy import VERSION as DISPLAY_VERSION
from .weather_data import BACKUP_POINT, BACKUP_SOURCE, PLACE, validate_forecast

START, END = 6, 18
AFTERNOON = frozenset(range(12, 17))  # The day's highest value is never guessed from the morning alone.
MAX_MODEL_AGE = timedelta(hours=24)
WET = re.compile(r'(?:lights?|heavy)?(rain|sleet|snow)(showers)?(andthunder)?')
DRY = frozenset(('clearsky', 'fair', 'partlycloudy', 'cloudy', 'fog'))


def _number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('Invalid backup forecast number')
    return value


def _hours(data, day):
    if data['geometry']['coordinates'][:2] != [BACKUP_POINT[1], BACKUP_POINT[0]]:
        raise ValueError('Backup forecast is for another place')
    units = data['properties']['meta']['units']
    if units['air_temperature'] != 'celsius' or units['precipitation_amount'] != 'mm' or units['cloud_area_fraction'] != '%':
        raise ValueError('Unexpected backup forecast units')
    hours = {}
    for entry in data['properties']['timeseries']:
        at = datetime.fromisoformat(entry['time'].replace('Z', '+00:00')).astimezone(TZ)
        coming = entry['data'].get('next_1_hours')
        if at.date() != day or not START <= at.hour < END or not coming:
            continue
        details = entry['data']['instant']['details']
        hours[at.hour] = (_number(details['air_temperature'], -40, 60), _number(details['cloud_area_fraction'], 0, 100),
                          _number(coming['details']['precipitation_amount'], 0, 500),
                          re.sub(r'_(?:day|night|polartwilight)$', '', coming['summary']['symbol_code']))
    if not AFTERNOON <= set(hours):
        raise ValueError('Backup forecast does not cover the day')
    return [hours[hour] for hour in sorted(hours)]


def _condition(hours):
    cloud = sum(h[1] for h in hours) / len(hours)
    sky = 'Açık' if cloud < 10 else 'Az bulutlu' if cloud < 30 else 'Parçalı bulutlu' if cloud < 75 else 'Çok bulutlu'
    wet = [WET.fullmatch(h[3]) for h in hours if h[3] not in DRY]
    if None in wet:
        raise ValueError('Unknown backup weather symbol')
    if not wet:
        foggy = sum(h[3] == 'fog' for h in hours)
        return sky + (', yer yer sisli' if 0 < foggy < len(hours) / 2 else ', sisli' if foggy else '')
    kinds = {match[1] for match in wet}
    if kinds == {'snow'}:
        fall = 'kar yağışlı'
    elif kinds == {'rain'}:
        fall = 'sağanak yağışlı' if all(match[2] for match in wet) else 'yağmurlu'
    else:
        fall = 'karla karışık yağmurlu'
    if any(match[3] for match in wet):
        fall = 'gök gürültülü ' + fall
    elif sum(h[2] for h in hours) < 1:
        fall = 'hafif ' + fall
    return sky + ', ' + ('yer yer ' if len(wet) < len(hours) / 2 else '') + fall


def day_forecast(text, day, at):
    """(condition, highest temperature) of one day's 06:00-18:00 hours."""
    data = json.loads(text)
    updated = datetime.fromisoformat(data['properties']['meta']['updated_at'].replace('Z', '+00:00'))
    if not at - MAX_MODEL_AGE <= updated <= at + timedelta(minutes=5):
        raise ValueError('Old backup forecast')
    hours = _hours(data, day)
    return _condition(hours), math.floor(max(h[0] for h in hours) + .5)


def parse_backup(text, at):
    at = at.astimezone(TZ)
    day = at.date()
    condition, high = day_forecast(text, day, at)
    # MGM's daytime bulletin leaves the night value empty too; it is not guessed here.
    value = dict(date=day.isoformat(), place=PLACE, condition=condition, low=None, high=high,
                 period_start=datetime.combine(day, time(START), TZ).isoformat(),
                 period_end=datetime.combine(day, time(END), TZ).isoformat(), fetched_at=at.isoformat(),
                 source_url=BACKUP_SOURCE, display_version=DISPLAY_VERSION, brand_version=BRAND_VERSION)
    validate_forecast(value)
    from .security import assert_no_secrets
    assert_no_secrets(value)
    return value


def backup_reader():
    from .collect import Fetcher
    return Fetcher([{'url': BACKUP_SOURCE, 'enabled': True, 'transient_retries': 1}])


def read_backup(reader, clock):
    text, _ = reader.get(BACKUP_SOURCE)
    return parse_backup(text, clock())
