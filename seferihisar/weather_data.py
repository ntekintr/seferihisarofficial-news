"""Public daily forecast contract. Standard library only for durable-state validation."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta

from .domain import TZ, digest
from .weather_copy import VERSION as DISPLAY_VERSION
from .brand import logo_path

SOURCE = 'https://www.mgm.gov.tr/tahmin/gunluk-tahmin.aspx?b=3'
# Used only when MGM gives no usable bulletin; see weather_backup.py.
PLACE = 'Seferihisar'
BACKUP_POINT = (38.1951, 26.8385)
BACKUP_SOURCE = f'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={BACKUP_POINT[0]}&lon={BACKUP_POINT[1]}'
BACKUP_CREDIT = 'Hava verisi: MET Norway'  # CC BY 4.0 asks for the name.
SITE = 'https://ntekintr.github.io/seferihisarofficial-news'
FIELDS = {'date', 'place', 'condition', 'low', 'high', 'period_start', 'period_end', 'fetched_at', 'source_url'}
RESULTS = {'prepared', 'published', 'already_published', 'outside_window', 'disabled', 'source_unavailable',
           'forecast_invalid', 'forecast_stale', 'not_ready', 'media_not_deployed', 'awaiting_resolution', 'uncertain',
           'forecast_temperature_missing', 'forecast_district_missing', 'forecast_period_missing',
           'source_timeout', 'source_tls_failed', 'source_http_error', 'source_connection_failed', 'source_robots_denied',
           'forecast_text_review_required', 'forecast_text_unreadable',
           # Resolution of an uncertain claim (14 Dec 2026); see weather.resolve_weather.
           'retry_ready', 'retry_claimed', 'retry_uncertain', 'not_published', 'container_published'}
STATES = {'prepared', 'blocked', 'publishing', 'published', 'uncertain'}
# 08:00 Turkish time stays the target. When GitHub drops or delays the morning
# runs, the same day's story may still go out once until this hour (exclusive).
PUBLISH_START_HOUR, PUBLISH_END_HOUR = 8, 12


def validate_forecast(value):
    if (not isinstance(value, dict) or not FIELDS <= set(value)
            or not set(value) <= FIELDS | {'display_version', 'brand_version'}):
        raise ValueError('Invalid forecast fields')
    if 'display_version' in value and value['display_version'] != DISPLAY_VERSION:
        raise ValueError('Unknown forecast display version')
    if 'brand_version' in value:
        logo_path(value['brand_version'])
    day = date.fromisoformat(value['date'])
    if day.isoformat() != value['date'] or value['place'] != 'Seferihisar' or value['source_url'] not in (SOURCE, BACKUP_SOURCE):
        raise ValueError('Invalid forecast identity')
    if not isinstance(value['condition'], str) or not 2 <= len(value['condition']) <= 240 or not re.fullmatch(r'[\w\s,;:.()°/–%-]+', value['condition']):
        raise ValueError('Invalid forecast description')
    temperatures = [value[k] for k in ('low', 'high') if value[k] is not None]
    if (not temperatures or any(type(v) is not int or not -40 <= v <= 60 for v in temperatures)
            or (len(temperatures) == 2 and value['low'] > value['high'])):
        raise ValueError('Invalid forecast temperature')
    stamps = [datetime.fromisoformat(value[k]) for k in ('period_start', 'period_end', 'fetched_at')]
    if any(s.tzinfo is None for s in stamps):
        raise ValueError('Forecast timezone missing')
    start, end, fetched = [s.astimezone(TZ) for s in stamps]
    morning = datetime.combine(day, time(8), TZ)
    if not start <= morning < end or not timedelta(hours=12) <= end-start <= timedelta(hours=30):
        raise ValueError('Forecast does not cover this morning')
    if not start-timedelta(hours=6) <= fetched < end:
        raise ValueError('Forecast retrieval outside validity')
    return value


def credit(forecast):
    """Name on the card, only for the source whose licence asks for it."""
    return BACKUP_CREDIT if forecast['source_url'] == BACKUP_SOURCE else None


def asset_id(forecast):
    validate_forecast(forecast)
    # A changed prediction or renderer receives a new URL; checking again alone does not.
    values = {k: v for k, v in forecast.items() if k != 'fetched_at'}
    version = 'daily-weather-snail-3d-v3:' if 'display_version' in forecast else 'daily-weather-snail-3d-v2:'
    return digest(version + json.dumps(values, ensure_ascii=False, sort_keys=True))


def fresh(forecast, at):
    validate_forecast(forecast)
    at = at.astimezone(TZ)
    fetched = datetime.fromisoformat(forecast['fetched_at']).astimezone(TZ)
    # 27 Dec 2026: MGM's own validity period decides, not the age of our last
    # read. The bulletin must have been read today and must still be running.
    return (forecast['date'] == at.date().isoformat() == fetched.date().isoformat() and
            datetime.fromisoformat(forecast['period_start']) <= at < datetime.fromisoformat(forecast['period_end']) and
            fetched <= at+timedelta(minutes=5))
