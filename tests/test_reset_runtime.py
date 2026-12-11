"""Run the maintenance CLI against synthetic, isolated runtime directories."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from core.bootstrap import bootstrap
from test_oura import Keys, Platform

SCRIPT = Path(__file__).with_name('reset_runtime.py')


class ResetRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'runtime'
        self.keys=Keys()

    def run_reset(self,*args,root=None):
        result=subprocess.run([sys.executable,str(SCRIPT),'--runtime-dir',str(root or self.root),*args],
                              capture_output=True,text=True,timeout=10)
        return result,json.loads(result.stdout) if result.stdout.strip() else None

    def test_old_core_reset_discards_health_schema_and_preserves_binding(self):
        runtime, account, _ = self.health_runtime()
        with runtime.repository.connect() as db:
            db.execute('DROP TABLE unified_records')
            db.execute('DROP TABLE channel_integration_receipts')
            db.execute('DROP TABLE channel_records')
            db.execute('CREATE TABLE unified_records (entity_id TEXT PRIMARY KEY)')
            for table in ('channel_projections', 'channel_projected_heads', 'channel_projection_receipts'):
                db.execute(f'CREATE TABLE {table} (connection_id TEXT)')
            db.execute('UPDATE metadata SET version=1')
        rejected, _ = self.run_reset('--unified-data')
        self.assertNotEqual(rejected.returncode, 0)
        applied, result = self.run_reset('--unified-data', '--oura-data', '--apply')
        self.assertEqual(applied.returncode, 0, result)
        fresh = bootstrap(self.root, key_store=self.keys)
        ops = fresh.operations(account.account_id)
        self.assertEqual(ops.accounts.default(), account)
        self.assertEqual(len(ops.authorization.status('oura')), 1)
        self.assertEqual(ops.health.query(entity='daily_activity').records, ())
        with fresh.repository.connect() as db:
            self.assertEqual(db.execute('SELECT version FROM metadata').fetchone()[0], 2)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='channel_projections'").fetchone())

    def populated_runtime(self):
        from core.adapters.link.oura import OuraLink
        runtime=bootstrap(self.root,key_store=self.keys)
        account=runtime.operations().accounts.initialize()
        ops=runtime.operations(account.account_id)
        runtime.engine.links['oura']=OuraLink(runtime.paths,runtime.archive,request=Platform())
        session=ops.authorization.prepare('oura',client_id='synthetic-client',client_secret='synthetic-secret',
                                         redirect_uri='http://localhost:8765/oura/callback')
        from urllib.parse import parse_qs,urlsplit
        state=parse_qs(urlsplit(session['authorization_url']).query)['state'][0]
        ops.authorization.complete('oura',session['session_id'],state=state,code='synthetic-code')
        demo=ops.connections.connect('demo')
        (self.root/'output').mkdir(exist_ok=True)
        (self.root/'output/report.html').write_text('synthetic report')
        return runtime,account,demo

    def health_runtime(self, *, fail_mapping=False):
        from core.adapters.link.oura.transport import RawResponse
        runtime,account,demo=self.populated_runtime()
        ops=runtime.operations(account.account_id)
        link=runtime.engine.links['oura']
        if fail_mapping:
            runtime.engine.integrators['oura'].integrate=lambda *_:(_ for _ in ()).throw(ValueError('Synthetic mapping failure'))
        link.transport=lambda *a,**kw:RawResponse(200,{},json.dumps({'data':[
            {'id':'synthetic-activity','day':'2026-01-01','steps':123,'future_private_field':'private-health-marker'}
        ],'next_token':None}).encode())
        result=ops.sync.run(source='oura',start='2026-01-01',end='2026-01-02',items=['daily_activity'])
        self.assertEqual(result['status'],'partial' if fail_mapping else 'succeeded',result)
        ops.sync.run(connection_id=demo.connection_id,start='2026-01-01T00:00:00Z',end='2026-01-04T00:00:00Z')
        return runtime,account,demo

    def count(self,relative,table):
        with closing(sqlite3.connect(self.root/relative)) as db:
            return db.execute('SELECT count(*) FROM '+table).fetchone()[0]

    def test_data_preview_preserves_payloads_and_describes_new_targets(self):
        runtime,account,_=self.health_runtime()
        result,report=self.run_reset('--oura-data','--unified-data')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(report['applied'])
        self.assertIn('oura-data',report['plan'])
        self.assertIn('unified-data',report['plan'])
        self.assertEqual(len(runtime.operations(account.account_id).health.query(entity='daily_activity').records),1)
        for value in ('synthetic-secret','synthetic-access','private-health-marker'):
            self.assertNotIn(value,result.stdout+result.stderr)

    def test_unified_reset_preserves_channels_auth_accounts_and_can_recover_offline(self):
        runtime,account,_=self.health_runtime()
        ops=runtime.operations(account.account_id)
        before=ops.connections.list()
        family=ops.accounts.create('Synthetic family')
        with runtime.repository.connect() as db:
            db.execute('INSERT INTO policies VALUES(?,?)',(account.account_id,'{"sources":["oura"]}'))
        channel=self.root/'data/providers/oura/health.sqlite3'
        with closing(sqlite3.connect(channel)) as db:
            ciphertexts=db.execute('SELECT payload FROM revisions ORDER BY revision_id').fetchall()
        archives={p:p.read_bytes() for p in (self.root/'data/archive').rglob('*.enc')}
        result,report=self.run_reset('--unified-data','--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(ops.accounts.default(),account)
        self.assertEqual(ops.connections.list(),before)
        self.assertIn(family,ops.accounts.list())
        self.assertEqual(len(ops.authorization.status('oura')),1)
        self.assertTrue((self.root/'output/report.html').exists())
        for table in ('records','unified_records','source_heads','batches','channel_records',
                      'channel_integration_receipts','jobs'):
            self.assertEqual(self.count('data/core.sqlite3',table),0,table)
        with closing(sqlite3.connect(channel)) as db:
            self.assertEqual(db.execute('SELECT payload FROM revisions ORDER BY revision_id').fetchall(),ciphertexts)
            self.assertEqual(db.execute('SELECT count(*) FROM revisions WHERE acknowledged!=0').fetchone()[0],0)
        self.assertTrue(all(p.read_bytes()==value for p,value in archives.items()))
        with runtime.repository.connect() as db:
            self.assertEqual(db.execute('SELECT policy_json FROM policies WHERE account_id=?',(account.account_id,)).fetchone()[0],'{"sources":["oura"]}')
        runtime.engine.links['oura'].transport=lambda *a,**kw:(_ for _ in ()).throw(AssertionError('Recovery must stay offline'))
        recovered=ops.sync.recover()
        self.assertEqual(recovered['status'],'succeeded',recovered)
        self.assertEqual(len(ops.health.query(entity='daily_activity').records),1)
        self.assertGreater(self.count('data/core.sqlite3','records'),0)

    def test_oura_and_unified_reset_keeps_binding_and_other_source_archives(self):
        runtime,account,demo=self.health_runtime()
        demo_archives={p:p.read_bytes() for p in (self.root/'data/archive/demo').rglob('*.enc')}
        result,_=self.run_reset('--oura-data','--unified-data','--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse((self.root/'data/providers/oura/health.sqlite3').exists())
        self.assertFalse((self.root/'data/archive/oura').exists())
        self.assertTrue(all(p.read_bytes()==value for p,value in demo_archives.items()))
        ops=runtime.operations(account.account_id)
        self.assertEqual(len(ops.authorization.status('oura')),1)
        self.assertEqual(len(ops.connections.list()),2)
        self.assertEqual(ops.accounts.default(),account)
        self.assertTrue((self.root/'output/report.html').exists())
        # New clients can sync again without rebinding or purge suppression.
        from core.adapters.link.oura import OuraLink
        from core.adapters.link.oura.transport import RawResponse
        fresh=bootstrap(self.root,key_store=self.keys)
        fresh.engine.links['oura']=OuraLink(fresh.paths,fresh.archive,request=Platform(),
            transport=lambda *a,**kw:RawResponse(200,{},b'{"data":[],"next_token":null}'))
        synced=fresh.operations(account.account_id).sync.run(source='oura',start='2026-01-01',end='2026-01-02',items=['daily_activity'])
        self.assertEqual(synced['status'],'succeeded',synced)

    def test_all_selective_targets_compose_and_are_idempotent(self):
        runtime,account,demo=self.health_runtime()
        for _ in range(2):
            result,_=self.run_reset('--oura-auth','--oura-data','--unified-data','--outputs','--apply')
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        ops=runtime.operations(account.account_id)
        self.assertEqual(ops.authorization.status('oura'),[])
        self.assertEqual(ops.connections.list(),[demo])
        self.assertEqual(ops.accounts.default(),account)
        self.assertFalse((self.root/'output').exists())
        self.assertTrue((self.root/'data/archive/demo').exists())

    def test_oura_data_alone_refuses_unified_references_before_any_mutation(self):
        runtime,account,_=self.health_runtime()
        result,report=self.run_reset('--oura-data','--outputs','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('--unified-data',report['error'])
        self.assertTrue((self.root/'output/report.html').exists())
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)
        self.assertTrue((self.root/'data/providers/oura/health.sqlite3').exists())

    def test_auth_plus_unified_requires_channel_cleanup_and_preserves_state_on_refusal(self):
        runtime,account,_=self.health_runtime()
        result,report=self.run_reset('--oura-auth','--unified-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('--oura-data',report['error'])
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)

    def test_oura_data_only_clears_unintegrated_data_and_keeps_other_health_data(self):
        runtime,account,_=self.health_runtime(fail_mapping=True)
        before=self.count('data/core.sqlite3','records')
        result,_=self.run_reset('--oura-data','--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(self.count('data/core.sqlite3','records'),before)
        self.assertFalse((self.root/'data/archive/oura').exists())
        self.assertFalse((self.root/'data/providers/oura/health.sqlite3').exists())
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)

    def test_oura_data_can_be_cleared_after_a_separate_unified_reset(self):
        runtime,account,_=self.health_runtime()
        for target in ('--unified-data','--oura-data'):
            result,_=self.run_reset(target,'--apply')
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse((self.root/'data/providers/oura/health.sqlite3').exists())
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)

    def test_active_sync_lease_refuses_all_cleanup_before_mutation(self):
        import fcntl
        self.health_runtime()
        lock=next((self.root/'data/sync-locks').iterdir())
        with lock.open('r+b') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            result,report=self.run_reset('--unified-data','--oura-data','--outputs','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('synchronization is running',report['error'])
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)
        self.assertTrue((self.root/'output/report.html').exists())

    def test_busy_writer_refuses_cleanup_instead_of_waiting(self):
        import fcntl
        self.populated_runtime()
        with (self.root/'data/writer.lock').open('r+b') as stream:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            result,report=self.run_reset('--outputs','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Runtime is busy',report['error'])
        self.assertTrue((self.root/'output/report.html').exists())

    def test_channel_parent_symlink_and_unknown_schema_refuse_before_core_cleanup(self):
        runtime,account,_=self.health_runtime()
        archive=self.root/'data/archive'
        saved=self.root/'data/archive-kept'
        archive.rename(saved)
        archive.symlink_to(saved,target_is_directory=True)
        result,_=self.run_reset('--oura-data','--unified-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)
        self.assertTrue(list((saved/'oura').rglob('*.enc')))
        archive.unlink();saved.rename(archive)
        with closing(sqlite3.connect(self.root/'data/providers/oura/health.sqlite3')) as db:
            db.execute('UPDATE metadata SET version=999');db.commit()
        result,_=self.run_reset('--oura-data','--unified-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)

    def test_auth_reset_detects_channel_references_even_without_jobs(self):
        runtime,account,_=self.health_runtime()
        with runtime.repository.connect() as db:db.execute('DELETE FROM jobs')
        result,_=self.run_reset('--oura-auth','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)

    def test_auth_reset_also_checks_orphaned_channel_sidecars(self):
        runtime,account,_=self.populated_runtime()
        sidecar=self.root/'data/providers/oura/health.sqlite3-wal'
        sidecar.write_bytes(b'synthetic orphaned channel sidecar')
        result,report=self.run_reset('--oura-auth','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('--oura-data',report['error'])
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)
        result,_=self.run_reset('--oura-data','--oura-auth','--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse(sidecar.exists())

    def test_unified_reset_refuses_unknown_channel_outboxes(self):
        self.health_runtime()
        other=self.root/'data/providers/unknown'
        other.mkdir();(other/'health.sqlite3').write_text('synthetic unsupported channel')
        result,report=self.run_reset('--unified-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('unknown channel outbox',report['error'])
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)

    def test_oura_archive_leaf_symlink_is_unlinked_without_deleting_external_data(self):
        self.health_runtime()
        import shutil
        archive=self.root/'data/archive/oura'
        shutil.rmtree(archive)
        outside=Path(self.tmp.name)/'outside-archives'
        outside.mkdir();(outside/'keep.txt').write_text('synthetic unrelated data')
        archive.symlink_to(outside,target_is_directory=True)
        result,_=self.run_reset('--oura-data','--unified-data','--apply')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse(archive.is_symlink())
        self.assertEqual((outside/'keep.txt').read_text(),'synthetic unrelated data')

    def test_hardlinked_channel_database_refuses_cleanup_before_core_mutation(self):
        import os
        self.health_runtime()
        channel=self.root/'data/providers/oura/health.sqlite3'
        outside=Path(self.tmp.name)/'linked.sqlite3'
        os.link(channel,outside)
        result,_=self.run_reset('--unified-data','--oura-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertTrue(outside.exists())
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)

    def test_failed_core_clear_rolls_back_core_and_leaves_replay_safe_outbox(self):
        runtime,account,_=self.health_runtime()
        with runtime.repository.connect() as db:
            db.execute("CREATE TRIGGER refuse_reset BEFORE DELETE ON records BEGIN SELECT RAISE(ABORT,'synthetic reset failure'); END")
        result,_=self.run_reset('--unified-data','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertGreater(self.count('data/core.sqlite3','unified_records'),0)
        self.assertGreater(self.count('data/core.sqlite3','channel_integration_receipts'),0)
        with closing(sqlite3.connect(self.root/'data/providers/oura/health.sqlite3')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM revisions WHERE acknowledged=0').fetchone()[0],1)
        with runtime.repository.connect() as db:db.execute('DROP TRIGGER refuse_reset')
        ops=runtime.operations(account.account_id)
        recovered=ops.sync.recover()
        self.assertEqual(recovered['status'],'succeeded',recovered)
        self.assertEqual(len(ops.health.query(entity='daily_activity').records),1)

    def test_oura_preview_does_not_change_binding_or_expose_secrets(self):
        runtime,account,_=self.populated_runtime()
        result,report=self.run_reset('--oura-auth')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(report['applied'])
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)
        self.assertNotIn('synthetic-secret',result.stdout+result.stderr)
        self.assertTrue((self.root/'output/report.html').exists())

    def test_oura_reset_preserves_account_default_other_sources_and_outputs(self):
        runtime,account,demo=self.populated_runtime()
        result,report=self.run_reset('--oura-auth','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        ops=runtime.operations(account.account_id)
        self.assertEqual(ops.authorization.status('oura'),[])
        self.assertEqual(ops.accounts.default(),account)
        self.assertEqual(ops.connections.list(),[demo])
        self.assertTrue((self.root/'output/report.html').exists())
        with closing(sqlite3.connect(self.root/'data/providers/oura/auth.sqlite3')) as db:
            for table in ('applications','sessions','bindings'):
                self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
        again,_=self.run_reset('--oura-auth','--apply')
        self.assertEqual(again.returncode,0,again.stderr)

    def test_full_reset_preserves_unknown_files_and_supports_fresh_initialization(self):
        runtime,account,_=self.populated_runtime()
        (self.root/'apps').mkdir()
        (self.root/'apps/test.py').write_text('synthetic consumer')
        (self.root/'keep.txt').write_text('unrelated file')
        result,report=self.run_reset('--all','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((self.root/'data/core.sqlite3').exists())
        self.assertFalse((self.root/'output').exists())
        self.assertFalse((self.root/'apps').exists())
        self.assertEqual((self.root/'keep.txt').read_text(),'unrelated file')
        self.assertTrue((self.root/'data/writer.lock').exists())
        fresh=bootstrap(self.root,key_store=self.keys)
        self.assertIsNone(fresh.operations().accounts.default())
        self.assertNotEqual(fresh.operations().accounts.initialize().account_id,account.account_id)

    def test_output_cleanup_never_follows_symlinks_or_external_output_index(self):
        runtime=bootstrap(self.root,key_store=self.keys)
        external=Path(self.tmp.name)/'external'
        external.mkdir();(external/'keep.txt').write_text('outside runtime')
        (self.root/'data/output-roots.json').write_text(json.dumps([str(external)]))
        (self.root/'output').symlink_to(external,target_is_directory=True)
        result,report=self.run_reset('--outputs','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((external/'keep.txt').read_text(),'outside runtime')
        self.assertFalse((self.root/'output').is_symlink())
        self.assertTrue((self.root/'data/core.sqlite3').exists())
        self.assertIn(str(external.resolve()),report['external_outputs_preserved'])

    def test_combined_targets_and_missing_runtime_are_idempotent(self):
        runtime,account,_=self.populated_runtime()
        result,_=self.run_reset('--oura-auth','--outputs','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((self.root/'output').exists())
        self.assertEqual(runtime.operations(account.account_id).accounts.default(),account)
        missing=Path(self.tmp.name)/'missing'
        for flags in [('--all',),('--all','--apply'),('--oura-data','--unified-data'),
                      ('--oura-data','--unified-data','--oura-auth','--apply')]:
            result,_=self.run_reset(*flags,root=missing)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(missing.exists())

    def test_refuses_unsafe_roots_and_symlinked_data(self):
        repo=SCRIPT.parents[1]
        for root in (repo,repo/'tests',repo/'.venv',Path.home()):
            result,_=self.run_reset('--all','--apply',root=root)
            self.assertNotEqual(result.returncode,0)
        external=Path(self.tmp.name)/'external'
        external.mkdir();(external/'keep.txt').write_text('preserve')
        self.root.mkdir();(self.root/'data').symlink_to(external,target_is_directory=True)
        result,_=self.run_reset('--all','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((external/'keep.txt').read_text(),'preserve')

    def test_auth_reset_refuses_health_dependencies_before_any_changes(self):
        runtime,account,_=self.populated_runtime()
        with runtime.repository.connect() as db:
            connection=db.execute("SELECT connection_id FROM connections WHERE source='oura'").fetchone()[0]
            db.execute("INSERT INTO jobs VALUES('synthetic-job',?,?,?,'sync',NULL,NULL,'failed',NULL,'2026-01-01T00:00:00Z')",
                       (account.account_id,account.account_id,connection))
        result,_=self.run_reset('--oura-auth','--outputs','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(len(runtime.operations(account.account_id).authorization.status('oura')),1)
        self.assertTrue((self.root/'output/report.html').exists())

    def test_registered_internal_outputs_are_cleaned_but_corrupt_index_does_not_block_full_reset(self):
        runtime=bootstrap(self.root,key_store=self.keys,output_dir='custom-outputs')
        runtime.paths.output.mkdir()
        (runtime.paths.output/'synthetic.html').write_text('synthetic report')
        result,_=self.run_reset('--outputs','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(runtime.paths.output.exists())
        (self.root/'data/output-roots.json').write_text('invalid synthetic index')
        result,report=self.run_reset('--all','--apply')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(report['warnings'])
        self.assertFalse((self.root/'data/core.sqlite3').exists())

    def test_symlinked_lock_never_changes_external_file_or_cleanup_targets(self):
        self.populated_runtime()
        outside=Path(self.tmp.name)/'outside.txt'
        outside.write_text('unrelated external file');outside.chmod(0o644)
        lock=self.root/'data/writer.lock'
        lock.unlink();lock.symlink_to(outside)
        result,_=self.run_reset('--outputs','--apply')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(outside.read_text(),'unrelated external file')
        self.assertEqual(outside.stat().st_mode & 0o777,0o644)
        self.assertTrue((self.root/'output/report.html').exists())
