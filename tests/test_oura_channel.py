"""Synthetic Oura channel persistence and recovery tests."""
import json
from pathlib import Path
import tempfile
import unittest
from cryptography.fernet import Fernet
from core.config import RuntimePaths
from core.infrastructure.archive import ArchiveStore
from core.language.models import Connection, HealthError


class MemoryKeys:
    demo_only = False
    def __init__(self):
        self.values = {}
    def get(self, name, *, create=False):
        if name not in self.values:
            if not create:
                raise HealthError('KEY_UNAVAILABLE', 'Synthetic key unavailable')
            self.values[name] = Fernet.generate_key()
        return self.values[name]


class ChannelTests(unittest.TestCase):
    def setUp(self):
        from core.adapters.link.oura.channel_store import OuraChannelStore
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths = RuntimePaths.resolve(self.tmp.name)
        self.keys = MemoryKeys()
        self.archive = ArchiveStore(self.paths, self.keys)
        self.store = OuraChannelStore(self.paths, self.archive)
        self.connection = Connection('oura-one', 'owner-one', 'oura', 'synthetic')

    def page(self, records, *, resource='daily_activity', start='2026-01-01', end='2026-01-02', ordinal=0, cursor=None, next_token=None, sequence=None, operation='synthetic'):
        context = dict(operation_id=operation, resource=resource, start=start, end=end,
                       kind='date', timezone='UTC', page_ordinal=ordinal,
                       acquisition_sequence=sequence or self.store.allocate(self.connection), request_cursor=cursor)
        body = records if resource == 'personal_info' else {'data': records, 'next_token': next_token}
        batch = self.archive.write(self.connection, json.dumps(body).encode(), context=context)
        return batch, self.store.ingest(self.connection, batch)

    def test_complete_fields_encrypted_revision_and_idempotent_outbox(self):
        payload = {'id': 'synthetic-activity', 'day': '2026-01-01', 'steps': 0,
                   'contributors': {'meet_daily_targets': None, 'new_field': [1, 2]},
                   'future': {'private-marker': 'synthetic-health-only'}}
        batch, page = self.page([payload])
        revision = self.store.pending(self.connection)[0]
        self.assertEqual(revision.payload, payload)
        self.assertEqual(revision.archive_id, batch.archive_id)
        self.assertEqual(self.archive.context(batch, self.connection)['resource'], 'daily_activity')
        self.assertEqual(self.store.ingest(self.connection, batch), page)
        self.assertEqual(len(self.store.pending(self.connection)), 1)
        self.store.acknowledge(self.connection, revision.revision_id)
        self.page([payload])
        self.assertEqual(self.store.pending(self.connection), [])
        self.assertEqual(self.store.get_revision(self.connection, revision.revision_id).payload, payload)
        self.assertNotIn(b'synthetic-health-only', self.store.path.read_bytes())
        self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)

    def test_late_old_acquisition_cannot_replace_new_head(self):
        old = self.store.allocate(self.connection)
        new = self.store.allocate(self.connection)
        self.page([{'id': 'x', 'steps': 20}], sequence=new)
        self.page([{'id': 'x', 'steps': 10}], sequence=old)
        self.assertEqual([r.payload['steps'] for r in self.store.pending(self.connection)], [20])
        self.page([{'id': 'x', 'steps': 30}])
        self.assertEqual([r.revision for r in self.store.pending(self.connection)], [1, 2])

    def test_conflicting_same_natural_key_rolls_back_whole_page(self):
        sample = {'timestamp': '2026-01-01T00:00:00Z', 'source': 'future-source', 'bpm': 60}
        with self.assertRaises(HealthError) as error:
            self.page([sample, dict(sample, bpm=61)], resource='heartrate')
        self.assertEqual(error.exception.code, 'CHANNEL_CONFLICT')
        self.assertEqual(self.store.pending(self.connection), [])
        self.assertEqual(len(self.archive.batches(self.connection)), 1)

    def test_owner_scope_missing_key_and_purge_fence(self):
        batch, page = self.page([{'id': 'x', 'steps': 0}])
        wrong = Connection('oura-one', 'owner-two', 'oura', 'synthetic')
        with self.assertRaises(HealthError):
            self.store.pending(wrong)
        self.keys.values.clear()
        with self.assertRaises(HealthError):
            self.store.pending(self.connection)
        self.assertEqual(self.keys.values, {})
        with self.assertRaises(HealthError):
            self.store.allocate(self.connection)
        self.assertEqual(self.keys.values, {})

    def test_purge_blocks_old_evidence_without_touching_other_owner(self):
        batch, _ = self.page([{'id': 'x'}])
        other = Connection('oura-two', 'owner-two', 'oura', 'synthetic')
        self.store.allocate(other)
        self.store.purge(self.connection)
        with self.assertRaises(HealthError):
            self.store.ingest(self.connection, batch)
        with self.assertRaises(HealthError):
            self.store.allocate(self.connection)
        self.assertEqual(self.store.pending(other), [])

    def test_collected_and_integrated_coverage_keep_gaps(self):
        _, first = self.page([{'id': 'x'}])
        self.store.complete_slice(self.connection, 'daily_activity', '2026-01-01', '2026-01-02', 'date', 'UTC', [first['page_id']])
        _, last = self.page([], start='2026-01-03', end='2026-01-04')
        self.store.complete_slice(self.connection, 'daily_activity', '2026-01-03', '2026-01-04', 'date', 'UTC', [last['page_id']])
        coverage = self.store.coverage(self.connection, 'daily_activity', 'date', 'UTC')
        self.assertEqual(coverage, {'floor': '2026-01-01', 'collected_through': '2026-01-02', 'integrated_through': None})
        self.store.acknowledge(self.connection, self.store.pending(self.connection)[0].revision_id)
        self.assertEqual(self.store.coverage(self.connection, 'daily_activity', 'date', 'UTC')['integrated_through'], '2026-01-02')
        _, middle = self.page([], start='2026-01-02', end='2026-01-03')
        self.store.complete_slice(self.connection, 'daily_activity', '2026-01-02', '2026-01-03', 'date', 'UTC', [middle['page_id']])
        self.assertEqual(self.store.coverage(self.connection, 'daily_activity', 'date', 'UTC')['integrated_through'], '2026-01-04')

    def test_incomplete_pagination_cannot_advance_coverage(self):
        _, first = self.page([], next_token='opaque')
        with self.assertRaises(HealthError):
            self.store.complete_slice(self.connection, 'daily_activity', '2026-01-01', '2026-01-02', 'date', 'UTC', [first['page_id']])
        _, last = self.page([], ordinal=1, cursor='opaque')
        self.store.complete_slice(self.connection, 'daily_activity', '2026-01-01', '2026-01-02', 'date', 'UTC', [first['page_id'], last['page_id']])
        self.assertEqual(self.store.coverage(self.connection, 'daily_activity', 'date', 'UTC')['collected_through'], '2026-01-02')

    def test_archive_context_survives_orphan_page_recovery(self):
        sequence = self.store.allocate(self.connection)
        batch = self.archive.write(self.connection, b'{"data":[{"id":"recovered"}],"next_token":null}', context=dict(operation_id='orphan',resource='daily_activity',start='2026-01-01',end='2026-01-02',kind='date',timezone='UTC',page_ordinal=0,acquisition_sequence=sequence))
        from core.adapters.link.oura.channel_store import OuraChannelStore
        reopened = OuraChannelStore(self.paths, self.archive)
        reopened.ingest(self.connection, batch)
        self.assertEqual(reopened.pending(self.connection)[0].upstream_id, 'recovered')

    def test_models_cover_snapshot_resources_and_retain_presence(self):
        from core.adapters.link.oura.channel_models import RESOURCE_MODELS, decode_resource
        self.assertEqual(len(RESOURCE_MODELS), 19)
        model = decode_resource('daily_activity', {'id':'x', 'steps':0, 'score':None, 'future':'kept'})
        self.assertEqual(model.field_presence['steps'], 'present')
        self.assertEqual(model.field_presence['score'], 'explicit_null')
        self.assertEqual(model.field_presence['day'], 'absent')
        self.assertEqual(model.extensions, {'future':'kept'})
        with self.assertRaises(HealthError):
            decode_resource('daily_activity', {'id':'x', 'steps':'wrong'})
        with self.assertRaises(HealthError):
            decode_resource('daily_activity', {'steps':0})

    def test_all_nineteen_models_retain_full_snapshot_shapes(self):
        from core.adapters.link.oura.channel_models import RESOURCE_MODELS, SCHEMAS, decode_resource
        def sample(schema):
            if '$ref' in schema:
                return sample(SCHEMAS[schema['$ref'].rsplit('/',1)[-1]])
            if 'anyOf' in schema:
                return sample(next(x for x in schema['anyOf'] if x.get('type') != 'null'))
            kind = schema.get('type')
            if kind == 'object':
                return {k: sample(v) for k,v in schema['properties'].items()}
            if kind == 'array':
                return [sample(schema['items'])]
            return {'integer':0, 'number':0.0, 'boolean':False, 'string':'synthetic', 'null':None}.get(kind)
        for resource, model in RESOURCE_MODELS.items():
            with self.subTest(resource=resource):
                payload = sample(model.schema)
                if 'timestamp' in payload:
                    payload['timestamp'] = '2026-01-01T00:00:00Z'
                payload['future_object'] = {'encoded': '999-new-signal'}
                decoded = decode_resource(resource,payload)
                self.assertEqual(decoded.payload,payload)
                if 'id' in payload:
                    self.assertEqual(decoded.id,payload['id'])
                if resource == 'daily_activity':
                    self.assertEqual(decoded.contributors.meet_daily_targets,0)

    def test_cursor_lookup_reads_committed_hash_index(self):
        batch, _ = self.page([], cursor='opaque', ordinal=1)
        context = self.archive.context(batch,self.connection)
        self.assertTrue(self.store.cursor_seen(self.connection,context,'opaque'))
        self.assertFalse(self.store.cursor_seen(self.connection,dict(context,operation_id='other'),'opaque'))

    def test_corrupt_or_unarchived_page_cannot_commit(self):
        from dataclasses import replace
        batch, _ = self.page([{'id':'x'}])
        before = self.store.pending(self.connection)
        with self.assertRaises(HealthError):
            self.store.ingest(self.connection,replace(batch,archive_id='missing'))
        self.assertEqual(self.store.pending(self.connection),before)

    def test_empty_reads_do_not_allocate_keys(self):
        self.assertEqual(self.store.pending(self.connection),[])
        self.assertEqual(self.store.coverage(self.connection,'sleep','date','UTC'), {'floor':None,'collected_through':None,'integrated_through':None})
        self.assertEqual(self.keys.values,{})

    def test_sample_exact_duplicates_do_not_duplicate_revisions(self):
        sample = {'timestamp':'2026-01-01T00:00:00Z','source':'future','bpm':0}
        _, page = self.page([sample,sample],resource='heartrate')
        self.assertEqual(len(page['revision_ids']),1)
        self.assertEqual(len(self.store.pending(self.connection)),1)

    def test_pagination_rejects_wrong_cursor_and_cross_operation(self):
        _, first = self.page([],next_token='opaque')
        _, second = self.page([],ordinal=1,cursor='wrong')
        with self.assertRaises(HealthError):
            self.store.complete_slice(self.connection,'daily_activity','2026-01-01','2026-01-02','date','UTC',[first['page_id'],second['page_id']])
        _, second = self.page([],ordinal=1,cursor='opaque',operation='another')
        with self.assertRaises(HealthError):
            self.store.complete_slice(self.connection,'daily_activity','2026-01-01','2026-01-02','date','UTC',[first['page_id'],second['page_id']])
        self.assertIsNone(self.store.coverage(self.connection,'daily_activity','date','UTC')['floor'])

    def test_snapshot_receipts_have_no_historical_coverage(self):
        sequence = self.store.allocate(self.connection)
        batch = self.archive.write(self.connection,b'{"id":"person","age":null,"email":"synthetic@example.invalid"}',context=dict(operation_id='snapshot',resource='personal_info',start=None,end=None,kind='snapshot',timezone='UTC',page_ordinal=0,acquisition_sequence=sequence))
        page = self.store.ingest(self.connection,batch)
        self.store.complete_slice(self.connection,'personal_info',None,None,'snapshot','UTC',[page['page_id']])
        self.assertEqual(self.store.coverage(self.connection,'personal_info','snapshot','UTC'),{'floor':None,'collected_through':None,'integrated_through':None})
        self.assertEqual(self.store.pending(self.connection)[0].payload['email'],'synthetic@example.invalid')

    def test_pending_count_is_independent_of_chunk_limit(self):
        self.page([{'id':str(i)} for i in range(4)])
        self.page([{'id':'sleep-record'}],resource='sleep')
        self.assertEqual(len(self.store.pending(self.connection,limit=2)),2)
        self.assertEqual(self.store.pending_count(self.connection),5)
        self.assertEqual(self.store.pending_count(self.connection,'daily_activity'),4)
        self.store.acknowledge(self.connection,self.store.pending(self.connection)[0].revision_id)
        self.assertEqual(self.store.pending_count(self.connection),4)

    def test_allocated_key_cannot_be_recreated_before_first_archive(self):
        sequence = self.store.allocate(self.connection)
        self.keys.values.clear()
        with self.assertRaises(HealthError):
            self.archive.write(self.connection,b'{"data":[]}',context={'acquisition_sequence':sequence})
        self.assertEqual(self.keys.values,{})

    def test_purged_reads_are_empty_and_do_not_require_keys(self):
        self.page([{'id':'x'}])
        self.store.purge(self.connection)
        self.keys.values.clear()
        self.assertEqual(self.store.pending(self.connection),[])
        self.assertEqual(self.store.pending_count(self.connection),0)
        self.assertIsNone(self.store.coverage(self.connection,'sleep','date','UTC')['floor'])
        with self.assertRaises(HealthError):
            self.store.allocate(self.connection)

    def test_nested_presence_and_extensions_preserve_null_samples(self):
        from core.adapters.link.oura.channel_models import decode_resource
        model = decode_resource('sleep',{'id':'x','heart_rate':{'interval':300.0,'items':[60,None,0],'timestamp':'2026-01-01T00:00:00Z','future':9}})
        self.assertEqual(model.field_presence['heart_rate.items.1'],'explicit_null')
        self.assertEqual(model.heart_rate.extensions,{'future':9})

    def test_time_coverage_orders_fractional_seconds_chronologically(self):
        sequence = self.store.allocate(self.connection)
        context = dict(operation_id='fraction',resource='heartrate',start='2026-01-01T00:00:00Z',end='2026-01-01T00:00:00.1Z',kind='time',timezone='UTC',page_ordinal=0,acquisition_sequence=sequence)
        batch = self.archive.write(self.connection,b'{"data":[],"next_token":null}',context=context)
        page = self.store.ingest(self.connection,batch)
        self.store.complete_slice(self.connection,'heartrate',context['start'],context['end'],'time','UTC',[page['page_id']])
        coverage = self.store.coverage(self.connection,'heartrate','time','UTC')
        from core.language.models import instant
        self.assertEqual(instant(coverage['collected_through']),'2026-01-01T00:00:00.100000Z')

    def test_offline_reconciliation_restores_terminal_slice_receipts(self):
        batch, _ = self.page([{'id':'x'}],next_token='opaque')
        self.page([],ordinal=1,cursor='opaque')
        self.assertIsNone(self.store.coverage(self.connection,'daily_activity','date','UTC')['floor'])
        self.assertEqual(self.store.reconcile_slices(self.connection),1)
        self.assertEqual(self.store.reconcile_slices(self.connection),1)
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['collected_through'],'2026-01-02')
        self.assertIsNone(self.store.coverage(self.connection,'daily_activity','date','UTC')['integrated_through'])
        self.store.acknowledge(self.connection,self.store.pending(self.connection)[0].revision_id)
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['integrated_through'],'2026-01-02')

    def test_offline_reconciliation_does_not_complete_incomplete_chain(self):
        self.page([],next_token='opaque')
        self.assertEqual(self.store.reconcile_slices(self.connection),0)
        self.assertIsNone(self.store.coverage(self.connection,'daily_activity','date','UTC')['floor'])

    def test_cleanup_can_resume_purging_connection_without_payload_key(self):
        from dataclasses import replace
        batch, _ = self.page([{'id':'x'}])
        self.keys.values.clear()
        self.store.purge(replace(self.connection,status='purging'))
        self.store.purge(replace(self.connection,status='purging'))
        self.assertEqual(self.keys.values,{})
        self.assertEqual(self.store.pending(self.connection),[])
        with self.assertRaises(HealthError):
            self.store.ingest(self.connection,batch)

    def test_new_pending_overlap_caps_older_integrated_frontier(self):
        _, first = self.page([{'id':'x','steps':1}],start='2026-01-01',end='2026-01-04')
        self.store.complete_slice(self.connection,'daily_activity','2026-01-01','2026-01-04','date','UTC',[first['page_id']])
        self.store.acknowledge(self.connection,self.store.pending(self.connection)[0].revision_id)
        _, newer = self.page([{'id':'x','steps':2}],start='2026-01-02',end='2026-01-03',operation='newer')
        self.store.complete_slice(self.connection,'daily_activity','2026-01-02','2026-01-03','date','UTC',[newer['page_id']])
        coverage = self.store.coverage(self.connection,'daily_activity','date','UTC')
        self.assertEqual(coverage['collected_through'],'2026-01-04')
        self.assertEqual(coverage['integrated_through'],'2026-01-02')
        self.store.acknowledge(self.connection,self.store.pending(self.connection)[0].revision_id)
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['integrated_through'],'2026-01-04')

    def test_incomplete_new_page_still_caps_older_integrated_freshness(self):
        _, first = self.page([{'id':'x','steps':1}],start='2026-01-01',end='2026-01-04')
        self.store.complete_slice(self.connection,'daily_activity','2026-01-01','2026-01-04','date','UTC',[first['page_id']])
        self.store.acknowledge(self.connection,self.store.pending(self.connection)[0].revision_id)
        self.page([{'id':'x','steps':2}],start='2026-01-02',end='2026-01-03',operation='incomplete',next_token='cursor')
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['integrated_through'],'2026-01-02')

    def test_archive_scan_yields_before_enumerating_remaining_paths(self):
        batch, _ = self.page([{'id':'first'}])
        path = self.archive._directory(self.connection) / (batch.archive_id + '.enc')
        class RemainingNotVisited(Exception):
            pass
        import os
        with os.scandir(path.parent) as entries:
            entry = next(item for item in entries if item.name == path.name)
        class LazyEntries:
            def __enter__(self):
                return self
            def __exit__(self,*args):
                return False
            def __iter__(self):
                yield entry
                raise RemainingNotVisited()
        from unittest.mock import patch
        with patch('core.infrastructure.archive.os.scandir',return_value=LazyEntries()):
            scan = self.archive.scan(self.connection)
            self.assertEqual(next(scan),batch)
            with self.assertRaises(RemainingNotVisited):
                next(scan)
            # Existence checks stop after the first entry instead of requesting
            # the deliberately inaccessible remainder of the directory.
            self.assertTrue(self.archive.has_evidence(self.connection))

    def test_recovery_finds_complete_chain_before_newer_incomplete_retry(self):
        self.page([],next_token='old')
        self.page([],ordinal=1,cursor='old')
        self.page([],next_token='new')
        self.assertEqual(self.store.reconcile_slices(self.connection),1)
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['collected_through'],'2026-01-02')

    def test_recovery_finds_new_complete_branch_after_old_dead_end(self):
        self.page([],next_token='shared')
        self.page([],ordinal=1,cursor='shared',next_token='dead')
        self.page([],ordinal=1,cursor='shared',next_token='live')
        self.page([],ordinal=2,cursor='live')
        self.assertEqual(self.store.reconcile_slices(self.connection),1)
        self.assertEqual(self.store.coverage(self.connection,'daily_activity','date','UTC')['collected_through'],'2026-01-02')

    def test_equivalent_offsets_and_fractional_seconds_form_contiguous_coverage(self):
        windows = [
            ('2026-01-01T08:00:00+08:00','2026-01-01T08:00:00.1+08:00'),
            ('2026-01-01T00:00:00.100000Z','2026-01-01T00:00:00.20Z'),
        ]
        for index,(start,end) in enumerate(windows):
            sequence = self.store.allocate(self.connection)
            context = dict(operation_id='fractional-offset-'+str(index),resource='heartrate',start=start,end=end,
                           kind='time',timezone='UTC',page_ordinal=0,acquisition_sequence=sequence)
            batch = self.archive.write(self.connection,b'{"data":[],"next_token":null}',context=context)
            page = self.store.ingest(self.connection,batch)
            self.store.complete_slice(self.connection,'heartrate',start,end,'time','UTC',[page['page_id']])
        coverage = self.store.coverage(self.connection,'heartrate','time','UTC')
        self.assertEqual(coverage,dict(floor='2026-01-01T00:00:00.000000Z',
                                    collected_through='2026-01-01T00:00:00.200000Z',
                                    integrated_through='2026-01-01T00:00:00.200000Z'))

    def test_existing_channel_reads_do_not_enumerate_archive_names(self):
        self.page([{'id':'x'}])
        from unittest.mock import patch
        with patch.object(self.archive,'_directory',side_effect=AssertionError('Existing channel state must not rescan archives')):
            self.assertEqual(self.store.pending(self.connection)[0].upstream_id,'x')
            self.assertEqual(self.store.allocate(self.connection),2)

    def test_sequenced_archive_write_skips_archive_name_enumeration(self):
        self.page([{'id':'x'}])
        sequence = self.store.allocate(self.connection)
        from unittest.mock import patch
        with patch('os.scandir',side_effect=AssertionError('Sequenced writes must not rescan archives')):
            batch = self.archive.write(self.connection,b'{"data":[]}',context={'acquisition_sequence':sequence})
        self.assertEqual(self.archive.read(batch,self.connection),b'{"data":[]}')

    def test_mapping_budget_retains_exact_evidence_and_pending_revision(self):
        from core.adapters.integration.oura import OuraIntegrator
        payload = {'id':'dense','day':'2026-01-01','sleep_phase_30_sec':'12'*2500}
        batch,_ = self.page([payload],resource='sleep')
        committed = self.store.pending(self.connection)[0]
        with self.assertRaises(HealthError) as failure:
            OuraIntegrator().integrate(committed, None)
        self.assertEqual(failure.exception.code,'MAPPING_BUDGET')
        self.assertEqual(self.store.pending(self.connection),[committed])
        self.assertEqual(json.loads(self.archive.read(batch,self.connection))['data'][0],payload)
