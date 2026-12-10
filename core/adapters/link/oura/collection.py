"""Registry-driven serial Oura acquisition into archived, committed channel pages."""
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
import math
import tempfile
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from ....language.models import HealthError
from ....language.progress import ProgressSink

BASE = 'https://api.ouraring.com/v2/usercollection/'


@dataclass(frozen=True)
class Resource:
    name: str
    window: str = 'date'
    scopes: tuple = ('daily',)
    max_days: int = 21


REGISTRY = {resource.name: resource for resource in (
    Resource('daily_activity'), Resource('daily_cardiovascular_age', scopes=('heart_health',)),
    Resource('daily_readiness'), Resource('daily_resilience', scopes=('stress',)),
    Resource('daily_sleep'), Resource('daily_spo2', scopes=('spo2',)),
    Resource('daily_stress', scopes=('stress',)), Resource('enhanced_tag', scopes=('tag',)),
    Resource('heartrate', 'time', ('heartrate',), 1), Resource('personal_info', 'snapshot', ('personal',)),
    Resource('rest_mode_period'), Resource('ring_battery_level', 'time', ('ring_configuration',), 1),
    Resource('ring_configuration', 'snapshot', ('ring_configuration',)), Resource('session', scopes=('session',)),
    Resource('sleep'), Resource('sleep_time'), Resource('tag', scopes=('tag',)),
    Resource('vO2_max', scopes=('heart_health',)), Resource('workout', scopes=('workout',)),
)}


def describe_resources():
    return [asdict(resource) for resource in REGISTRY.values()]


def _bounds(resource, start, end, kind, timezone):
    if resource.window == 'snapshot':
        return None, None, 'snapshot'
    try:
        zone = ZoneInfo(timezone)
        if kind == 'date':
            lower, upper = date.fromisoformat(start), date.fromisoformat(end)
        elif kind == 'time' and resource.window == 'time':
            lower, upper = datetime.fromisoformat(start.replace('Z', '+00:00')), datetime.fromisoformat(end.replace('Z', '+00:00'))
            if lower.tzinfo is None or upper.tzinfo is None:
                raise ValueError()
        else:
            raise ValueError()
        if lower >= upper:
            raise ValueError()
        return lower, upper, kind
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise HealthError('OURA_WINDOW_INVALID', 'Select a valid exclusive date or timezone-aware instant range') from None


def _filters(resource, lower, upper, kind, timezone):
    if resource.window == 'snapshot':
        return {}
    if resource.window == 'date':
        # The snapshot does not specify end inclusivity. Share the logical end
        # with the next slice: exclusive servers lose no final date, inclusive
        # servers return overlap retained completely and deduplicated by identity.
        return {'start_date': lower.isoformat(), 'end_date': upper.isoformat()}
    if kind == 'date':
        zone = ZoneInfo(timezone)
        lower = datetime.combine(lower, datetime.min.time(), zone)
        upper = datetime.combine(upper, datetime.min.time(), zone)
    return {'start_datetime': lower.isoformat(), 'end_datetime': upper.isoformat()}


def _retry_delay(headers, attempt, wall_clock):
    headers = {str(key).lower(): value for key, value in headers.items()}
    raw = headers.get('retry-after')
    try:
        if raw is not None:
            try:
                return max(0, float(raw))
            except ValueError:
                return max(0, parsedate_to_datetime(raw).timestamp() - wall_clock())
        if 'x-ratelimit-reset' in headers:
            return max(0, float(headers['x-ratelimit-reset']) - wall_clock())
    except (ValueError, TypeError, OverflowError):
        pass
    return float(2 ** attempt)


class Collector:
    def __init__(self, link, *, progress=None):
        self.link = link
        self.sleep_used = 0
        self.progress = ProgressSink.wrap(progress)

    def response(self, connection, url, *, details=None):
        link = self.link
        refreshed = False
        details = details or {}
        for attempt in range(3):
            token = link._access_token(connection)
            metadata = {**details, 'attempt': attempt + 1}
            self.progress.emit('request_started', **metadata)
            request_started = link.clock()
            elapsed = None
            try:
                response = link.transport(url, token=token, timeout=link.request_timeout,
                                          max_bytes=link.page_bytes, clock=link.clock)
                elapsed = max(0, link.clock() - request_started)
                if elapsed > link.request_timeout:
                    raise HealthError('OURA_REQUEST_TIMEOUT', 'Oura request exceeded its total deadline', retryable=True)
                if len(response.body) > link.page_bytes:
                    raise HealthError('OURA_PAGE_TOO_LARGE', 'Oura page exceeds the bounded byte budget', retryable=True)
            except HealthError as failure:
                if elapsed is None and self.progress.callback is not None:
                    elapsed = max(0, link.clock() - request_started)
                self.progress.emit('request_failed', error_code=failure.code,
                                   elapsed_seconds=elapsed or 0, **metadata)
                if failure.code not in ('OURA_NETWORK_UNAVAILABLE', 'PLATFORM_UNAVAILABLE') or attempt == 2:
                    raise
                response = None
            except Exception:
                if self.progress.callback is not None:
                    self.progress.emit('request_failed', error_code='OURA_REQUEST_FAILED',
                                       elapsed_seconds=max(0, link.clock() - request_started), **metadata)
                raise
            if response is not None:
                self.progress.emit('request_finished', http_status=response.status,
                                   bytes_received=len(response.body),
                                   elapsed_seconds=elapsed, **metadata)
                if response.status == 200:
                    return response
                if response.status == 401 and not refreshed:
                    self.progress.emit('request_retry', http_status=401, retry_after=0, **metadata)
                    link._access_token(connection, force_refresh=True, rejected_token=token)
                    refreshed = True
                    continue
                if response.status == 403:
                    raise HealthError('OURA_RESOURCE_FORBIDDEN', 'Oura resource is unavailable; check consent, subscription or platform availability')
                if response.status == 401:
                    raise HealthError('OURA_REAUTHORIZE_REQUIRED', 'Oura rejected the replacement access token; authorize again')
                if response.status != 429 and not 500 <= response.status <= 599:
                    raise HealthError('OURA_REQUEST_REJECTED', 'Oura rejected the resource request')
                if attempt == 2:
                    raise HealthError('OURA_PLATFORM_UNAVAILABLE', 'Oura retry attempts were exhausted', retryable=True)
            delay = _retry_delay(response.headers if response else {}, attempt, link.wall_clock)
            if not math.isfinite(delay) or delay > 30 - self.sleep_used:
                raise HealthError('OURA_RETRY_BUDGET', 'Oura requires a delay beyond the retry budget', retryable=True)
            self.sleep_used += delay
            self.progress.emit('request_retry', retry_after=delay, **metadata)
            link.sleep(delay)
        raise HealthError('OURA_PLATFORM_UNAVAILABLE', 'Oura retry attempts were exhausted', retryable=True)

    def collect(self, connection, resource_name, start, end, kind, timezone, operation_id, commit_guard):
        if resource_name not in REGISTRY:
            raise HealthError('OURA_ITEMS_INVALID', 'Select a supported Oura resource')
        resource = REGISTRY[resource_name]
        lower, upper, kind = _bounds(resource, start, end, kind, timezone)
        if kind == 'snapshot':
            yield from self.slice(connection, resource, lower, upper, kind, timezone, operation_id, commit_guard)
            return
        while lower < upper:
            stop = min(upper, lower + timedelta(days=resource.max_days))
            yield from self.slice(connection, resource, lower, stop, kind, timezone, operation_id, commit_guard)
            lower = stop

    def slice(self, connection, resource, lower, upper, kind, timezone, operation_id, guard, depth=0):
        link, store = self.link, self.link.channel_store()
        context = {'operation_id': operation_id, 'resource': resource.name,
                   'start': lower.isoformat() if lower is not None else None,
                   'end': upper.isoformat() if upper is not None else None,
                   'kind': kind, 'timezone': timezone}
        cursor = None
        try:
            # IDs are disk-backed; no cursor chain or page payload accumulation.
            with tempfile.TemporaryFile(mode='w+t') as page_ids:
                for ordinal in range(link.page_limit):
                    filters = _filters(resource, lower, upper, kind, timezone)
                    if cursor is not None:
                        filters['next_token'] = cursor
                    with guard():
                        acquisition = store.allocate(connection)
                    url = BASE + resource.name + ('?' + urlencode(filters) if filters else '')
                    details = {key: context[key] for key in ('resource', 'start', 'end', 'kind', 'timezone')}
                    details['page'] = ordinal + 1
                    response = self.response(connection, url, details=details)
                    page_context = dict(context, page_ordinal=ordinal, acquisition_sequence=acquisition, request_cursor=cursor,
                                        transport_filters=_filters(resource, lower, upper, kind, timezone))
                    with guard():
                        batch = link.archive.write(connection, response.body, context=page_context)
                        receipt = store.ingest(connection, batch)
                        next_cursor = receipt['next_token']
                        if next_cursor is not None and store.cursor_seen(connection, context, next_cursor):
                            raise HealthError('OURA_CURSOR_CYCLE', 'Oura repeated a pagination cursor')
                        page_ids.write(batch.archive_id + '\n')
                        if next_cursor is None:
                            page_ids.seek(0)
                            store.complete_slice(connection, resource.name, context['start'], context['end'], kind,
                                                 timezone, (line.strip() for line in page_ids))
                    receipt['count'] = receipt['record_count']
                    # Drop the exact response before handing committed metadata to Engine.
                    del response
                    self.progress.emit('page_committed', received=receipt['record_count'],
                                       new_revisions=len(receipt['revision_ids']), **details)
                    yield receipt
                    if next_cursor is None:
                        return
                    cursor = next_cursor
                raise HealthError('OURA_PAGE_BUDGET', 'Oura pagination exceeded the bounded page budget', retryable=True)
        except HealthError as failure:
            if failure.code not in ('OURA_REQUEST_TIMEOUT', 'OURA_PAGE_TOO_LARGE'):
                raise
            minimum = timedelta(days=1) if kind == 'date' else timedelta(minutes=1)
            if kind == 'snapshot' or upper - lower < minimum * 2 or depth >= 16:
                raise
            span = upper - lower
            middle = lower + (timedelta(days=max(1, span.days // 2)) if kind == 'date' else span / 2)
            self.progress.emit('window_split', resource=resource.name,
                               start=lower.isoformat(), end=upper.isoformat(), kind=kind,
                               timezone=timezone, midpoint=middle.isoformat(), error_code=failure.code)
            yield from self.slice(connection, resource, lower, middle, kind, timezone, operation_id, guard, depth + 1)
            yield from self.slice(connection, resource, middle, upper, kind, timezone, operation_id, guard, depth + 1)
