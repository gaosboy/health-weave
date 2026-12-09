import json
import tempfile
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet

from core.bootstrap import bootstrap
from core.language.models import HealthError


class Keys:
    def __init__(self):
        self.values = {}
    def get(self, name, *, create=False):
        if name not in self.values:
            if not create:
                raise HealthError('KEY_UNAVAILABLE', 'Missing synthetic key')
            self.values[name] = Fernet.generate_key()
        return self.values[name]


class ChannelLink:
    contract_version = '1'
    version = '2'
    source = 'oura'
    synthetic = False

    def __init__(self, paths, archive):
        self.paths, self.archive = paths, archive
        self.fail_mapping = False
        self.items = [{'id': 'activity-1', 'day': '2026-01-01', 'steps': 0,
                       'active_calories': 12, 'total_calories': 1200}]
        self.calls = []
    def describe(self):
        return {'source': 'oura', 'channel_model': True, 'resources': [
            {'name': 'daily_activity', 'window': 'date'}, {'name': 'sleep', 'window': 'date'}]}
    def bind(self, connection):
        pass
    def fetch(self, connection, window):
        raise AssertionError('Old fetch must not be called')
    def normalize(self, connection, batch):
        raise AssertionError('Old normalize must not be called')
    def channel_store(self):
        from core.adapters.link.oura.channel_store import OuraChannelStore
        return OuraChannelStore(self.paths, self.archive)
    def map_revision(self, revision):
        if self.fail_mapping:
            raise HealthError('MAPPING_FAILED', 'Synthetic mapping failure')
        from core.adapters.link.oura.mapper import map_revision
        return map_revision(revision)
    def collect(self, connection, resource, start, end, kind, timezone, operation_id, commit_guard):
        store = self.channel_store()
        self.calls.append((resource, start, end))
        with commit_guard():
            seq = store.allocate(connection)
        raw = json.dumps({'data': self.items if resource == 'daily_activity' else [], 'next_token': None}).encode()
        with commit_guard():
            batch = self.archive.write(connection, raw, context={
                'resource': resource, 'start': start, 'end': end, 'kind': kind, 'timezone': timezone,
                'operation_id': operation_id, 'page_ordinal': 0, 'acquisition_sequence': seq})
            page = store.ingest(connection, batch)
            store.complete_slice(connection, resource, start, end, kind, timezone, [page['page_id']])
        yield page


class ChannelSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = bootstrap(self.tmp.name, key_store=Keys(), link_factories=(ChannelLink,))
        actor = self.runtime.operations().accounts.create('Synthetic actor')
        self.ops = self.runtime.operations(actor.account_id)
        self.owner = self.ops.accounts.create('Synthetic owner')
        self.conn = self.ops.connections.connect('oura', account_id=self.owner.account_id)
        self.link = self.runtime.engine.links['oura']
    def sync(self, **extra):
        args = dict(account_id=self.owner.account_id, connection_id=self.conn.connection_id,
                    start='2026-01-01', end='2026-01-03', items=('daily_activity',))
        args.update(extra)
        return self.ops.sync.run(**args)
    def test_channel_then_unified_query_and_idempotency(self):
        result = self.sync()
        self.assertEqual(result['status'], 'succeeded', result)
        records = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity').records
        self.assertEqual(records[0].payload.steps, 0)
        self.assertEqual(self.ops.health.query(entity='daily_activity').records, ())
        self.assertEqual(result['actor_account_id'], self.ops.context.actor_account_id)
        self.assertEqual(result['items'][0]['collected_through'], '2026-01-03')
        self.assertEqual(result['items'][0]['integrated_through'], '2026-01-03')
        self.sync()
        again = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity').records
        self.assertEqual([(r.entity_id, r.revision) for r in records], [(r.entity_id, r.revision) for r in again])
    def test_mapping_failure_retains_channel_and_recovers_offline(self):
        self.link.fail_mapping = True
        result = self.sync()
        self.assertEqual(result['status'], 'partial', result)
        self.assertEqual(result['items'][0]['collected_through'], '2026-01-03')
        self.assertIn(result['items'][0]['integrated_through'], (None, '2026-01-01'))
        self.assertTrue(self.link.channel_store().pending(self.conn))
        self.link.fail_mapping = False
        with patch.object(self.link, 'collect', side_effect=AssertionError('No network in recovery')):
            recovered = self.ops.sync.recover(account_id=self.owner.account_id)
        self.assertEqual(recovered['status'], 'succeeded', recovered)
        self.assertFalse(self.link.channel_store().pending(self.conn))
        self.assertEqual(len(self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity').records), 1)
    def test_incremental_requires_baseline_then_uses_overlap(self):
        with self.assertRaises(HealthError) as error:
            self.sync(mode='incremental', start=None, end='2026-01-05')
        self.assertEqual(error.exception.code, 'INITIAL_SYNC_REQUIRED')
        self.sync()
        result = self.sync(mode='incremental', start=None, end='2026-01-05')
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual(self.link.calls[-1][1], '2026-01-01')
    def test_wrong_owner_does_not_fetch(self):
        with self.assertRaises(HealthError):
            self.ops.sync.run(connection_id=self.conn.connection_id, start='2026-01-01', end='2026-01-03', items=('daily_activity',))
        self.assertEqual(self.link.calls, [])
    def test_purge_channel_and_public_records(self):
        self.sync()
        self.ops.data.purge_connection(self.conn.connection_id, account_id=self.owner.account_id)
        self.assertEqual(self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity').records, ())
        self.assertFalse(self.link.channel_store().pending(self.conn))
        with self.assertRaises(HealthError) as error:
            self.link.channel_store().allocate(self.conn)
        self.assertEqual(error.exception.code, 'CONNECTION_PURGED')

    def test_query_envelope_and_pending_coverage_are_truthful(self):
        self.link.fail_mapping = True
        self.sync()
        snapshot = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertGreater(snapshot.coverage['pending_batches'], 0)
        self.assertEqual(snapshot.coverage['channels'][0]['collected_through'], '2026-01-03')
        self.assertIsNone(snapshot.coverage['channels'][0]['integrated_through'])
        self.link.fail_mapping = False
        self.ops.sync.recover(account_id=self.owner.account_id)
        snapshot = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertEqual(snapshot.records[0].reporting_date, '2026-01-01')

    def test_core_receipt_acknowledges_without_remapping(self):
        store = self.link.channel_store()
        with patch.object(store, 'acknowledge', side_effect=HealthError('ACK_FAILED', 'Synthetic interrupted ack')):
            with patch.object(self.link, 'channel_store', return_value=store):
                result = self.sync()
        self.assertEqual(result['status'], 'partial')
        self.link.fail_mapping = True
        recovered = self.ops.sync.recover(account_id=self.owner.account_id)
        self.assertEqual(recovered['status'], 'succeeded', recovered)
        self.assertFalse(store.pending(self.conn))

    def test_terminal_slice_is_reconciled_after_crash_before_completion(self):
        store = self.link.channel_store()
        with patch.object(store, 'complete_slice', side_effect=HealthError('COMMIT_FAILED', 'Synthetic crash')):
            with patch.object(self.link, 'channel_store', return_value=store):
                self.sync()
        self.ops.sync.recover(account_id=self.owner.account_id)
        coverage = store.coverage(self.conn, 'daily_activity', 'date', 'UTC')
        self.assertEqual(coverage['collected_through'], '2026-01-03')
        self.assertEqual(coverage['integrated_through'], '2026-01-03')

    def test_resource_selection_executes_registry_order(self):
        result = self.sync(items=('sleep', 'daily_activity'))
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual([call[0] for call in self.link.calls], ['daily_activity', 'sleep'])

    def test_public_query_pagination_checks_scope_and_revision(self):
        self.link.items.append({**self.link.items[0], 'id': 'activity-2', 'day': '2026-01-02'})
        self.sync()
        first = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity', limit=1)
        self.assertEqual(len(first.records), 1)
        cursor = first.coverage['next_cursor']
        second = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity', limit=1, cursor=cursor)
        self.assertNotEqual(first.records[0].entity_id, second.records[0].entity_id)
        with self.assertRaises(HealthError):
            self.ops.health.query(entity='daily_activity', cursor=cursor)

    def test_coverage_preserves_request_timezone(self):
        self.sync(timezone='Asia/Shanghai')
        query = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertTrue(any(item['timezone'] == 'Asia/Shanghai' for item in query.coverage['channels']))

    def test_recovery_does_not_interrupt_a_live_channel_run(self):
        from core.engine.channel_sync import ChannelSyncService
        from core.language.models import now
        with self.runtime.repository.connect() as db:
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?)', ('synthetic-running', self.ops.context.actor_account_id,
                       self.owner.account_id, self.conn.connection_id, 'channel_sync', None, None, 'running', None, now()))
        with ChannelSyncService(self.runtime.engine).lease(self.conn):
            result = self.ops.sync.recover(account_id=self.owner.account_id)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(self.ops.job('synthetic-running')['status'], 'running')


class ActualOuraPipelineTests(unittest.TestCase):
    def test_all_resources_use_channel_pipeline_and_offline_query(self):
        from core.adapters.link.oura import OuraLink
        from core.adapters.link.oura.transport import RawResponse
        from urllib.parse import parse_qs, urlsplit
        with tempfile.TemporaryDirectory() as root:
            calls = []
            def oauth(url, *, form=None, token=None):
                if form:
                    return {'access_token': 'synthetic-access', 'refresh_token': 'synthetic-refresh',
                            'expires_in': 86400, 'token_type': 'Bearer'}
                return {'id': 'synthetic-platform-user'}
            def transport(url, **kwargs):
                resource = urlsplit(url).path.rsplit('/', 1)[-1]
                calls.append(resource)
                if resource == 'personal_info':
                    body = {'id': 'synthetic-platform-user', 'age': 30, 'weight': 70, 'height': 1.7}
                elif resource == 'daily_activity':
                    body = {'data': [{'id': 'synthetic-day', 'day': '2026-01-01', 'steps': 23}], 'next_token': None}
                else:
                    body = {'data': [], 'next_token': None}
                return RawResponse(200, {}, json.dumps(body).encode())
            runtime = bootstrap(root, key_store=Keys(), link_factories=(lambda p,a: OuraLink(p,a,request=oauth,transport=transport),))
            actor = runtime.operations().accounts.create('Synthetic caller')
            ops = runtime.operations(actor.account_id)
            prepared = ops.authorization.prepare('oura', client_id='synthetic-client', client_secret='synthetic-secret', redirect_uri='http://localhost:8765/oura/callback')
            state = parse_qs(urlsplit(prepared['authorization_url']).query)['state'][0]
            conn = ops.authorization.complete('oura', prepared['session_id'], state=state, code='synthetic-code')
            result = ops.sync.run(connection_id=conn.connection_id, start='2026-01-01', end='2026-01-02')
            self.assertEqual(result['status'], 'succeeded', result)
            self.assertEqual(len(calls), 19)
            self.assertEqual(len(set(calls)), 19)
            record = ops.health.query(entity='daily_activity').records[0]
            self.assertEqual(record.payload.steps, 23)
            self.assertEqual(record.reporting_date, '2026-01-01')
            with patch.object(runtime.engine.links['oura'], 'transport', side_effect=AssertionError('No network')):
                self.assertEqual(ops.sync.recover()['status'], 'succeeded')
                self.assertEqual(ops.health.explain(record.entity_id)['selected']['source'], 'oura')

class DeviceQueryTests(unittest.TestCase):
    def test_device_queries_have_separate_public_scope(self):
        from core.engine.channel_sync import ChannelSyncService
        from core.language.channel import ChannelRevision
        from core.adapters.link.oura.mapper import map_revision
        with tempfile.TemporaryDirectory() as root:
            runtime = bootstrap(root, key_store=Keys(), link_factories=(ChannelLink,))
            actor = runtime.operations().accounts.create('Synthetic owner')
            ops = runtime.operations(actor.account_id)
            conn = ops.connections.connect('oura')
            revision = ChannelRevision(actor.account_id, conn.connection_id, 'ring_configuration', 'ring-1', 1, 1,
                       {'id': 'ring-1', 'firmware_version': 'synthetic'}, 'archive', 'hash', 1)
            service = ChannelSyncService(runtime.engine)
            with service.guard(conn):
                service._apply(conn, revision, map_revision(revision), '1')
            self.assertEqual(len(ops.devices.query().records), 1)
            self.assertEqual(ops.health.query(entity='all').records, ())
            with self.assertRaises(HealthError):
                ops.health.query(entity='device_snapshot')

class IntegrationReviewRegressions(unittest.TestCase):
    setUp = ChannelSyncTests.setUp
    sync = ChannelSyncTests.sync
    def test_purge_invalidates_health_revision_and_cursor(self):
        self.link.items.append({**self.link.items[0], 'id': 'activity-2', 'day': '2026-01-02'})
        self.sync()
        first = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity', limit=1)
        self.ops.data.purge_connection(self.conn.connection_id, account_id=self.owner.account_id)
        current = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertGreater(current.data_revision, first.data_revision)
        with self.assertRaises(HealthError):
            self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity', cursor=first.coverage['next_cursor'])
    def test_superseded_invalid_revision_does_not_block_recovery(self):
        self.link.items[0]['steps'] = -1
        self.assertEqual(self.sync()['status'], 'partial')
        self.link.items[0]['steps'] = 1
        self.sync()
        result = self.ops.sync.recover(account_id=self.owner.account_id)
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual(self.link.channel_store().pending_count(self.conn), 0)
    def test_unified_instant_filter_normalizes_source_offset(self):
        from core.engine.channel_sync import ChannelSyncService
        from core.language.channel import ChannelRevision
        from core.adapters.link.oura.mapper import map_revision
        revision = ChannelRevision(self.owner.account_id, self.conn.connection_id, 'sleep', 'sleep-1', 999, 1,
            {'id': 'sleep-1', 'day': '2026-01-01', 'bedtime_start': '2026-01-01T22:00:00.1+08:00',
             'bedtime_end': '2026-01-02T06:00:00+08:00', 'total_sleep_duration': 26000}, 'archive', 'hash', 1)
        service = ChannelSyncService(self.runtime.engine)
        with service.guard(self.conn):
            service._apply(self.conn, revision, map_revision(revision), '1')
        query = self.ops.health.query(account_id=self.owner.account_id, entity='sleep_episode',
                    start='2026-01-01T14:00:00Z', end='2026-01-01T14:00:00.2Z')
        self.assertEqual(len(query.records), 1)
        self.assertEqual(query.records[0].start, '2026-01-01T14:00:00.100000Z')
    def test_channel_policy_rebuild_preserves_entity_ids(self):
        self.sync()
        first = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        from core.language.policies import IntegrationPolicy
        result = self.ops.integration.rebuild(account_id=self.owner.account_id, policy=IntegrationPolicy(sources=('oura',), version=2))
        self.assertEqual(result['status'], 'succeeded')
        second = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertEqual(first.records[0].entity_id, second.records[0].entity_id)
        self.assertEqual(second.records[0].provenance['policy_version'], 2)

class QueryBudgetTests(unittest.TestCase):
    setUp = ChannelSyncTests.setUp
    sync = ChannelSyncTests.sync
    def test_query_byte_budget_continues_without_loading_whole_result(self):
        self.link.items = [{**self.link.items[0], 'id': 'activity-' + str(i)} for i in range(20)]
        self.sync()
        from core.engine import channel_sync
        with patch.object(channel_sync, 'QUERY_PAGE_BYTES', 50000, create=True):
            first = self.ops.health.query(account_id=self.owner.account_id, entity='daily_activity')
        self.assertLess(len(first.records), 20)
        self.assertTrue(first.coverage['next_cursor'])
