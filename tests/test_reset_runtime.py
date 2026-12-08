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
                              capture_output=True,text=True)
        return result,json.loads(result.stdout) if result.stdout.strip() else None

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
        for flags in [('--all',),('--all','--apply')]:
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
