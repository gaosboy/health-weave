import tempfile
import unittest
from unittest.mock import patch

from health_app.bootstrap import bootstrap
from health_app.adapters.link.demo import DemoLink
from health_app.language.models import HealthError
from health_app.language.policies import IntegrationPolicy

START, END = '2026-01-01T00:00:00Z', '2026-01-04T00:00:00Z'


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = bootstrap(self.tmp.name, demo_keys=True)
        self.dad = self.runtime.operations().accounts.create('Dad')
        self.ops = self.runtime.operations(self.dad.account_id)
        self.mom = self.ops.accounts.create('Mom')
        self.conn = self.ops.connections.connect('demo', account_id=self.mom.account_id)

    def sync(self, **kwargs):
        return self.ops.sync.run(account_id=self.mom.account_id, connection_id=self.conn.connection_id, start=START, end=END, **kwargs)

    def test_pipeline_owner_self_evidence_and_restart(self):
        result = self.sync()
        self.assertEqual(result['status'], 'succeeded')
        mom = self.ops.health.query(account_id=self.mom.account_id)
        self.assertEqual([r.payload.value for r in mom.records], [60, 70, 80])
        self.assertTrue(all(r.account_id == self.mom.account_id for r in mom.records))
        self.assertEqual(self.ops.health.query(account_id='self').records, ())
        explanation = self.ops.health.explain(mom.records[0].entity_id, account_id=self.mom.account_id)
        self.assertEqual(explanation['selected']['source'], 'demo')
        self.assertTrue(explanation['selected']['archive_id'])
        reopened = bootstrap(self.tmp.name, demo_keys=True).operations(self.dad.account_id)
        self.assertEqual(len(reopened.health.query(account_id=self.mom.account_id).records), 3)
        self.assertEqual(result['actor_account_id'], self.dad.account_id)
        self.assertEqual(result['account_id'], self.mom.account_id)

    def test_repeated_sync_preserves_entity_ids_and_health_revisions(self):
        self.sync()
        first = self.ops.health.query(account_id=self.mom.account_id)
        self.sync()
        second = self.ops.health.query(account_id=self.mom.account_id)
        self.assertEqual([(r.entity_id, r.revision) for r in first.records], [(r.entity_id, r.revision) for r in second.records])
        self.assertEqual(first.data_revision, second.data_revision)

    def test_connection_scope_and_missing_actor_are_rejected(self):
        with self.assertRaises(HealthError):
            self.ops.sync.run(connection_id=self.conn.connection_id, start=START, end=END)
        with self.assertRaises(HealthError) as error:
            self.runtime.operations().health.query()
        self.assertEqual(error.exception.code, 'CALLER_REQUIRED')
        with self.assertRaises(HealthError):
            self.runtime.operations().accounts.create('Anonymous extra account')

    def test_link_cannot_register_a_batch_for_another_owner(self):
        dad_conn = self.ops.connections.connect('demo')
        batch = self.runtime.archive.write(dad_conn, b'{"records":[]}')
        with patch.object(DemoLink, 'fetch', return_value=iter([batch])):
            result = self.sync()
        self.assertEqual(result['errors'][0]['code'], 'EVIDENCE_MISMATCH')
        with self.runtime.repository.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0)

    def test_mapping_failure_retains_archive_and_recovery_applies_it(self):
        with patch.object(DemoLink, 'normalize', side_effect=HealthError('MAPPING_FAILED', 'Cannot map synthetic response')):
            failed = self.sync()
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        self.assertTrue(list((self.runtime.paths.data / 'archive').rglob('*.enc')))
        recovered = self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(recovered['status'], 'succeeded')
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 3)
        self.assertEqual(self.ops.sync.recover(account_id=self.mom.account_id)['applied'], 0)

    def test_archive_failure_leaves_no_applied_health_data(self):
        with patch.object(self.runtime.archive, 'write', side_effect=HealthError('ARCHIVE_UNAVAILABLE', 'Disk full')):
            failed = self.sync()
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        self.assertEqual(list((self.runtime.paths.data / 'archive').rglob('*.enc')), [])

    def test_transaction_failure_rolls_back_heads_records_and_receipts(self):
        with self.runtime.repository.connect() as db:
            db.execute("CREATE TRIGGER reject_records BEFORE INSERT ON records BEGIN SELECT RAISE(ABORT, 'test disk failure'); END")
        failed = self.sync()
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        with self.runtime.repository.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM source_heads').fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM batches WHERE status='applied'").fetchone()[0], 0)
            db.execute('DROP TRIGGER reject_records')
        self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 3)

    def test_rebuild_selects_second_source_without_changing_entity_identity(self):
        self.sync()
        secondary = self.ops.connections.connect('demo-secondary', account_id=self.mom.account_id)
        self.ops.sync.run(account_id=self.mom.account_id, connection_id=secondary.connection_id, start=START, end=END)
        first = self.ops.health.query(account_id=self.mom.account_id)
        self.ops.integration.rebuild(account_id=self.mom.account_id, policy=IntegrationPolicy(sources=('demo-secondary', 'demo'), version=2))
        second = self.ops.health.query(account_id=self.mom.account_id)
        self.assertEqual([r.entity_id for r in first.records], [r.entity_id for r in second.records])
        self.assertEqual([r.payload.value for r in second.records], [65, 75, 85])
        self.assertEqual(second.records[0].provenance['selected']['source'], 'demo-secondary')

    def test_purge_prevents_archive_resurrection_and_preserves_other_owner(self):
        self.sync()
        dad_conn = self.ops.connections.connect('demo')
        self.ops.sync.run(connection_id=dad_conn.connection_id, start=START, end=END)
        self.ops.data.purge_connection(self.conn.connection_id, account_id=self.mom.account_id)
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        self.assertEqual(len(self.ops.health.query().records), 3)

    def test_crash_after_archive_before_registration_is_recoverable(self):
        class InterruptedLink(DemoLink):
            def fetch(self, connection, window):
                next(super().fetch(connection, window))
                raise HealthError('INTERRUPTED', 'Synthetic interruption')
                yield
        runtime = bootstrap(self.tmp.name, demo_keys=True, link_factories=(InterruptedLink,))
        ops = runtime.operations(self.dad.account_id)
        failed = ops.sync.run(account_id=self.mom.account_id, connection_id=self.conn.connection_id, start=START, end=END)
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        result = self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(result['applied'], 1)
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records[0].payload.value, 60)

    def test_independent_link_factory_needs_no_core_change(self):
        from cryptography.fernet import Fernet
        class Keys:
            def __init__(self):
                self.values = {}
            def get(self, key, *, create=False):
                if create and key not in self.values:
                    self.values[key] = Fernet.generate_key()
                return self.values[key]
        runtime = bootstrap(self.tmp.name, key_store=Keys(), link_factories=(lambda p, a: DemoLink(p, a, source='third'),))
        ops = runtime.operations(self.dad.account_id)
        connection = ops.connections.connect('third')
        result = ops.sync.run(connection_id=connection.connection_id, start=START, end=END)
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual([r.payload.value for r in ops.health.query().records], [60, 70, 80])
        self.assertEqual(ops.sources()[0]['source'], 'third')

    def test_malformed_merge_cannot_commit_cross_owner_output(self):
        from dataclasses import replace
        from health_app.adapters.merge.observation import ObservationMerge
        class WrongOwner(ObservationMerge):
            def merge(self, request):
                return replace(super().merge(request), account_id='other-owner')
        runtime = bootstrap(self.tmp.name, demo_keys=True, merge_factories={'observation': WrongOwner})
        result = runtime.operations(self.dad.account_id).sync.run(account_id=self.mom.account_id, connection_id=self.conn.connection_id, start=START, end=END)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['errors'][0]['code'], 'INVALID_MERGE')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())

    def test_failed_purge_file_cleanup_resumes_without_restoring_data(self):
        self.sync()
        with patch('health_app.engine.sync.shutil.rmtree', side_effect=OSError('disk unavailable')):
            with self.assertRaises(HealthError):
                self.ops.data.purge_connection(self.conn.connection_id, account_id=self.mom.account_id)
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, ())
        recovered = self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(recovered['status'], 'succeeded')
        self.assertEqual(list((self.runtime.paths.data / 'archive').rglob('*.enc')), [])

    def test_applied_receipts_do_not_depend_on_mapper_for_recovery(self):
        self.sync()
        before = self.ops.health.query(account_id=self.mom.account_id)
        with patch.object(DemoLink, 'normalize', side_effect=HealthError('MAPPING_FAILED', 'Unavailable mapper')):
            result = self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(result['status'], 'succeeded')
        after = self.ops.health.query(account_id=self.mom.account_id)
        self.assertEqual(after.records, before.records)
        self.assertEqual(after.coverage['pending_batches'], 0)

    def test_incompatible_mapper_cannot_reinterpret_committed_heads(self):
        from dataclasses import replace
        self.sync()
        before = self.ops.health.query(account_id=self.mom.account_id)
        original = DemoLink.normalize
        def incompatible(link, connection, batch):
            return tuple(replace(c, observation=replace(c.observation, value=c.observation.value + 100), mapper_version='2') for c in original(link, connection, batch))
        with patch.object(DemoLink, 'normalize', incompatible), self.assertRaises(HealthError) as error:
            self.ops.integration.rebuild(account_id=self.mom.account_id)
        self.assertEqual(error.exception.code, 'REPLAY_INCOMPLETE')
        self.assertEqual(self.ops.health.query(account_id=self.mom.account_id).records, before.records)

    def test_recovery_continues_past_bad_mapping_and_corrupt_archive(self):
        self.runtime.archive.write(self.conn, b'{"invalid":1}')
        corrupt = self.runtime.archive.write(self.conn, b'{}')
        path = self.runtime.paths.data / 'archive' / self.conn.source / self.conn.connection_id / (corrupt.archive_id + '.enc')
        path.write_bytes(b'corrupt')
        from health_app.language.models import TimeRange
        list(self.runtime.engine.links['demo'].fetch(self.conn, TimeRange(START, END)))
        recovered = self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(recovered['status'], 'partial')
        self.assertEqual(recovered['applied'], 3)
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 3)
        self.assertEqual(self.ops.sync.recover(account_id=self.mom.account_id)['applied'], 0)

    def test_purge_removes_withdrawn_payloads_and_lineage_from_database(self):
        self.sync()
        self.ops.data.purge_connection(self.conn.connection_id, account_id=self.mom.account_id)
        with self.runtime.repository.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM records WHERE account_id=?', (self.mom.account_id,)).fetchone()[0], 0)

    def test_source_revision_update_tombstone_and_late_revision(self):
        import json
        self.sync()
        first = self.ops.health.query(account_id=self.mom.account_id).records[0]
        evidence = self.runtime.archive.batches(self.conn)[0]
        raw = json.loads(self.runtime.archive.read(evidence, self.conn))
        raw['records'][0].update(revision=2, value=90)
        self.runtime.archive.write(self.conn, json.dumps(raw).encode())
        self.ops.sync.recover(account_id=self.mom.account_id)
        updated = self.ops.health.query(account_id=self.mom.account_id).records[0]
        self.assertEqual((updated.entity_id, updated.payload.value), (first.entity_id, 90))
        self.assertGreater(updated.revision, first.revision)
        raw['records'][0].update(revision=3, deleted=True)
        self.runtime.archive.write(self.conn, json.dumps(raw).encode())
        self.ops.sync.recover(account_id=self.mom.account_id)
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 2)
        self.sync()  # stale revision 1 must not resurrect revision 3's tombstone
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 2)

    def test_partial_windows_reuse_fixed_daily_source_observations(self):
        self.sync()
        self.ops.sync.run(account_id=self.mom.account_id, connection_id=self.conn.connection_id,
                          start='2026-01-01T12:00:00Z', end='2026-01-03T12:00:00Z')
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 3)

    def test_merge_cannot_collapse_distinct_measurement_times(self):
        from dataclasses import replace
        from health_app.adapters.merge.observation import ObservationMerge
        class CollapsingMerge(ObservationMerge):
            def merge(self, request):
                result = super().merge(request)
                return replace(result, records=(replace(result.records[0], members=request.candidates),)) if request.candidates else result
        runtime = bootstrap(self.tmp.name, demo_keys=True, merge_factories={'observation': CollapsingMerge})
        result = runtime.operations(self.dad.account_id).sync.run(account_id=self.mom.account_id, connection_id=self.conn.connection_id, start=START, end=END)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['errors'][0]['code'], 'INVALID_MERGE')
        self.assertEqual(len(self.ops.health.query(account_id=self.mom.account_id).records), 1)
