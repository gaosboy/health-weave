"""Apple Health wire schema 1. Unknown native fields remain in the source tree."""
import json
import re
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

KINDS = ('quantity category correlation workout workout_route heartbeat_series electrocardiogram '
         'audiogram clinical attachment activity_summary characteristic sample').split()
LIMITS = dict(max_body_bytes=8 << 20, max_page_records=500, max_record_bytes=64 << 20, max_record_parts=32)


class Rejection(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def require(condition, code='INVALID_PAGE'):
    if not condition:
        raise Rejection(422, code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def decode(raw):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError()
        return obj
    try:
        obj = json.loads(raw.decode('utf8'), object_pairs_hook=unique)
        canonical(obj)  # Also reject overflow, nonfinite literals and unpaired surrogates.
        return obj
    except (ValueError, RecursionError, OverflowError):
        raise Rejection(400, 'INVALID_JSON') from None


def uuid(value):
    if not isinstance(value, str) or str(UUID(value)) != value.lower():
        raise ValueError()
    return value.lower()


def timestamp(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])', value):
        raise ValueError()
    return datetime.fromisoformat(value)


def day(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError()
    return result


def validate(page):
    try:
        require(isinstance(page, dict) and type(page['schema_version']) is int and page['schema_version'] == 1)
        require(type(page['terminal']) is bool and ('records' in page) != ('record_part' in page))
        resource, selection = page['resource'], page['selection']
        family, name = resource['kind'], resource['type_identifier']
        require(family in KINDS and re.fullmatch('[A-Za-z0-9_.-]{1,255}', name))
        mode = selection['kind']
        expected = {'activity_summary': 'report_day', 'characteristic': 'snapshot'}.get(family, 'time')
        require(mode == expected or mode == 'anchor' and expected == 'time')
        if mode in ('time', 'report_day'):
            ZoneInfo(selection['timezone'])
            parse = timestamp if mode == 'time' else day
            require(parse(selection['start']) < parse(selection['end']))
        if 'records' in page:
            require(isinstance(page['records'], list) and len(page['records']) <= LIMITS['max_page_records'])
        return family + '.' + name
    except (KeyError, TypeError, ValueError, OverflowError, ZoneInfoNotFoundError, OSError):
        raise Rejection(422, 'INVALID_PAGE') from None


def quantity(q):
    return type(q['value']) in (int, float) and isinstance(q['unit'], str) and bool(q['unit'])


def identity(record, page):
    family = page['resource']['kind']
    selection = page['selection']
    try:
        op = record['operation']
        if op not in ('upsert', 'delete'):
            raise ValueError()
        if family == 'characteristic':
            key = page['resource']['type_identifier']
        elif family == 'activity_summary':
            d, zone = day(record['report_day']), record['timezone']
            if zone != selection['timezone'] or not day(selection['start']) <= d < day(selection['end']):
                raise ValueError()
            key = f'{d}@{zone}'
        else:
            key = uuid(record['uuid'])
        if op == 'delete':
            return key
        data = record['data']
        if not isinstance(data, dict):
            raise ValueError()
        if family == 'characteristic':
            timestamp(record['observed_at'])
            if 'value' not in data and data.get('state') not in ('unknown', 'unreadable', 'null'):
                raise ValueError()
            return key
        start, end = timestamp(record['start_date']), timestamp(record['end_date'])
        if end < start or (selection['kind'] == 'time' and not
                           timestamp(selection['start']) <= start < timestamp(selection['end'])):
            raise ValueError()
        if family == 'activity_summary':
            tz = ZoneInfo(zone)
            if (start != datetime.combine(d, datetime.min.time(), tz) or
                    end != datetime.combine(d + timedelta(days=1), datetime.min.time(), tz)):
                raise ValueError()
        for field in ('metadata', 'device', 'source_revision'):
            if record.get(field) is not None and not isinstance(record[field], dict):
                raise ValueError()
        src = (record.get('source_revision') or {}).get('source')
        if src is not None and (not isinstance(src, dict) or not isinstance(src.get('bundle_identifier'), str)):
            raise ValueError()
        if family == 'quantity':
            if 'count' in data and (type(data['count']) is not int or data['count'] < 1):
                raise ValueError()
            if not quantity(data['quantity']) or not isinstance(data.get('series', []), list):
                raise ValueError()
            for item in data.get('series', []):
                if not quantity(item['quantity']) or not start <= timestamp(item['start_date']) <= timestamp(
                        item.get('end_date', item['start_date'])) <= end:
                    raise ValueError()
        elif family == 'category':
            if type(data['value']) is not int:
                raise ValueError()
            if 'in_bed_uuid' in data:
                uuid(data['in_bed_uuid'])
        elif family == 'correlation':
            if not isinstance(data['members'], list):
                raise ValueError()
            for member in data['members']:
                uuid(member['uuid'])
                if not isinstance(member['type_identifier'], str) or not member['type_identifier']:
                    raise ValueError()
        elif family == 'attachment':
            uuid(data['parent_uuid'])
        elif family == 'workout_route':
            uuid(data['workout_uuid'])
        return key
    except (KeyError, TypeError, ValueError, OverflowError):
        raise Rejection(422, 'INVALID_RECORD') from None
