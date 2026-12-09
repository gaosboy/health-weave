"""Synthetic collector tests: no platform authorization or health requests."""
from contextlib import contextmanager
import json
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit
from cryptography.fernet import Fernet
from core.bootstrap import bootstrap
from core.language.models import Connection, HealthError
from core.adapters.link.oura import OuraLink
from core.adapters.link.oura.collection import REGISTRY
from core.adapters.link.oura.transport import RawResponse


class Keys:
    demo_only = False
    def __init__(self): self.key = Fernet.generate_key()
    def get(self, name, *, create=False): return self.key


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.runtime = bootstrap(self.tmp.name, key_store=Keys())
        self.connection = Connection('synthetic-connection', 'synthetic-owner', 'oura', 'synthetic-user')
        self.calls = []; self.guarded = False
        self.responses = []
        def transport(url, **kwargs):
            self.assertFalse(self.guarded)
            self.calls.append((url, kwargs))
            response = self.responses.pop(0)
            if isinstance(response, Exception): raise response
            return response
        self.link = OuraLink(self.runtime.paths, self.runtime.archive, transport=transport, sleep=lambda _: None)
        self.link._access_token = lambda connection, **kw: 'synthetic-access'
    @contextmanager
    def guard(self):
        self.assertFalse(self.guarded); self.guarded = True
        try: yield
        finally: self.guarded = False
    def page(self, data=(), next_token=None):
        return RawResponse(200, {}, json.dumps({'data': list(data), 'next_token': next_token}, indent=2).encode())
    def collect(self, resource='daily_activity', start='2026-01-01', end='2026-01-23', **kwargs):
        return self.link.collect(self.connection, resource, start, end, kwargs.get('kind','date'), 'UTC', 'synthetic-run', self.guard)
    def test_registry_and_strict_serial_pages_slices_exact_evidence(self):
        self.assertEqual(len(REGISTRY), 19)
        self.responses = [self.page(next_token='next'), self.page(), self.page()]
        iterator = self.collect()
        first = next(iterator)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(first['count'], 0)
        batches = list(self.runtime.archive.batches(self.connection))
        self.assertEqual(self.runtime.archive.read(batches[0], self.connection), self.page(next_token='next').body)
        self.assertEqual(len(list(iterator)), 2)
        queries = [parse_qs(urlsplit(x[0]).query) for x in self.calls]
        self.assertEqual(queries[0]['end_date'], ['2026-01-22'])
        self.assertEqual(queries[1]['start_date'], ['2026-01-01'])
        self.assertEqual(queries[1]['next_token'], ['next'])
        self.assertEqual(queries[2]['start_date'], ['2026-01-22'])
    def test_empty_nonterminal_cycle_is_rejected(self):
        self.responses = [self.page(next_token='a'), self.page(next_token='b'), self.page(next_token='a')]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_CURSOR_CYCLE')
        self.assertEqual(len(self.calls), 3)
    def test_dense_date_windows_convert_to_one_day_instants(self):
        self.responses = [self.page(), self.page()]
        list(self.collect('heartrate', end='2026-01-03'))
        query = parse_qs(urlsplit(self.calls[0][0]).query)
        self.assertEqual(query['start_datetime'], ['2026-01-01T00:00:00+00:00'])
        self.assertEqual(query['end_datetime'], ['2026-01-02T00:00:00+00:00'])
        self.assertNotIn('limit', query)
    def test_malformed_completed_bytes_are_archived_before_failure(self):
        self.responses = [RawResponse(200, {}, b'not JSON')]
        with self.assertRaises(HealthError): list(self.collect(end='2026-01-02'))
        self.assertEqual(len(list(self.runtime.archive.batches(self.connection))), 1)
        self.assertEqual(len(self.calls), 1)
    def test_retry_after_budget_and_403_are_safe(self):
        self.responses = [RawResponse(429, {'Retry-After':'31'}, b'synthetic-private')]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_RETRY_BUDGET')
        self.responses = [RawResponse(403, {}, b'synthetic-private')]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_RESOURCE_FORBIDDEN')
        self.assertNotIn('synthetic-private', str(failure.exception))
    def test_oversize_splits_and_does_not_claim_parent(self):
        error = HealthError('OURA_PAGE_TOO_LARGE', 'Synthetic oversized page', retryable=True)
        self.responses = [error, self.page(), self.page()]
        list(self.collect(end='2026-01-03'))
        self.assertEqual(len(self.calls), 3)
        query = parse_qs(urlsplit(self.calls[1][0]).query)
        self.assertEqual(query['end_date'], ['2026-01-02'])
    def test_explicit_consent_adds_health_scope_with_identity(self):
        session = self.link.prepare('caller', 'owner', client_id='synthetic-client', client_secret='synthetic-secret', redirect_uri='http://localhost:8765/oura/callback', items=('sleep','heartrate'))
        scopes = parse_qs(urlsplit(session['authorization_url']).query)['scope'][0].split()
        self.assertEqual(set(scopes), {'extapi:personal','extapi:daily','extapi:heartrate'})
        self.assertTrue(self.link.describe()['channel_model'])
    def test_page_budget_and_minimum_split_failure(self):
        self.link.page_limit = 2
        self.responses = [self.page(next_token='a'), self.page(next_token='b')]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_PAGE_BUDGET')
        self.responses = [HealthError('OURA_REQUEST_TIMEOUT', 'Synthetic deadline', retryable=True)]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_REQUEST_TIMEOUT')
    def test_transient_attempts_are_bounded_and_retain_filters(self):
        self.responses = [RawResponse(500, {}, b''), RawResponse(429, {'Retry-After':'0'}, b''), self.page()]
        list(self.collect(end='2026-01-02'))
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(call[0] == self.calls[0][0] for call in self.calls))
    def test_malformed_cursor_does_not_complete_slice(self):
        self.responses = [RawResponse(200, {}, b'{"data":[],"next_token":42}')]
        with self.assertRaises(HealthError): list(self.collect(end='2026-01-02'))
    def test_transport_rejects_incomplete_and_enforces_total_deadline(self):
        from unittest.mock import patch
        from core.adapters.link.oura.transport import request_raw
        class Response:
            status = 200
            headers = {'Content-Length':'3'}
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read1(self,n):
                self.headers = {'Content-Length':'3'}
                return b''
        with patch('core.adapters.link.oura.transport._DeadlineHTTPSConnection') as connection:
            connection.return_value.getresponse.return_value = Response()
            with self.assertRaises(HealthError) as failure:
                request_raw('https://api.ouraring.com/v2/usercollection/sleep', token='synthetic')
            self.assertEqual(failure.exception.code, 'OURA_NETWORK_UNAVAILABLE')
    def test_one_shot_401_refresh_then_retry(self):
        access_calls = []
        def access(connection, **kwargs):
            access_calls.append(kwargs)
            return 'synthetic-replacement' if kwargs else 'synthetic-access'
        self.link._access_token = access
        self.responses = [RawResponse(401, {}, b''), self.page()]
        list(self.collect(end='2026-01-02'))
        self.assertEqual(sum(call.get('force_refresh',False) for call in access_calls), 1)
        self.assertEqual(len(self.calls), 2)
    def test_injected_transport_elapsed_deadline_is_rejected(self):
        ticks = iter([0, 31])
        self.link.clock = lambda: next(ticks)
        self.responses = [self.page()]
        with self.assertRaises(HealthError) as failure: list(self.collect(end='2026-01-02'))
        self.assertEqual(failure.exception.code, 'OURA_REQUEST_TIMEOUT')
    def test_transport_timeout_classifies_for_bisection(self):
        from unittest.mock import patch
        from core.adapters.link.oura.transport import request_raw
        with patch('core.adapters.link.oura.transport._DeadlineHTTPSConnection', side_effect=TimeoutError()):
            with self.assertRaises(HealthError) as failure:
                request_raw('https://api.ouraring.com/v2/usercollection/sleep', token='synthetic')
            self.assertEqual(failure.exception.code, 'OURA_REQUEST_TIMEOUT')
    def test_snapshots_ignore_historical_bounds_and_offer_no_coverage(self):
        self.responses = [RawResponse(200, {}, b'{"id":"synthetic-user","email":"private@example.invalid"}')]
        pages = list(self.collect('personal_info', start=None, end=None))
        self.assertEqual(pages[0]['count'], 1)
        self.assertNotIn('?', self.calls[0][0])
        self.assertEqual(self.link.channel_store().coverage(self.connection,'personal_info','snapshot','UTC')['collected_through'], None)
    def test_time_bisection_never_creates_subminute_windows(self):
        self.responses = [HealthError('OURA_PAGE_TOO_LARGE','Synthetic size',retryable=True)]
        with self.assertRaises(HealthError) as failure:
            list(self.collect('heartrate', start='2026-01-01T00:00:00Z', end='2026-01-01T00:01:30Z',kind='time'))
        self.assertEqual(failure.exception.code, 'OURA_PAGE_TOO_LARGE')
        self.assertEqual(len(self.calls), 1)
    def test_shared_date_boundary_retains_complete_returned_records(self):
        self.responses = [self.page([{'id':'boundary','day':'2026-01-02','steps':3}])]
        pages = list(self.collect(end='2026-01-02'))
        pending = self.link.channel_store().pending(self.connection)
        self.assertEqual(pages[0]['count'], 1)
        self.assertEqual(pending[0].payload['day'], '2026-01-02')
        coverage = self.link.channel_store().coverage(self.connection,'daily_activity','date','UTC')
        self.assertEqual(coverage['collected_through'], '2026-01-02')
        self.assertEqual(parse_qs(urlsplit(self.calls[0][0]).query)['end_date'], ['2026-01-02'])
