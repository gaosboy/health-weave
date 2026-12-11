"""Synthetic serial HTTP progress and human CLI output; no real Oura access."""
import contextlib
import io
import json
import unittest
from collections import Counter
from unittest.mock import patch

import test_oura as oauth
from core.applications.cli.main import main
from core.adapters.link.oura.transport import RawResponse
from core.language.models import HealthError


class ProgressTests(unittest.TestCase):
    setUp = oauth.OuraTests.setUp
    setup_ops = oauth.OuraTests.setup_ops
    prepare = oauth.OuraTests.prepare
    finish = oauth.OuraTests.finish

    def bind(self):
        self.ops = self.setup_ops()
        self.connection = self.finish(self.ops, self.prepare(self.ops))
        self.link.sleep = lambda _: None

    def page(self, items=(), next_token=None):
        return RawResponse(200, {}, json.dumps({'data': list(items), 'next_token': next_token}).encode())

    def responses(self):
        return [RawResponse(429, {'Retry-After': '0'}, b''),
                self.page([{'id': 'private-source-one', 'day': '2026-01-01', 'steps': 17}], 'private-cursor'),
                self.page([{'id': 'private-source-two', 'day': '2026-01-02', 'steps': 23}]), self.page()]

    def cli(self, *extra, tty=False, no_color=False, term='xterm-256color'):
        out, err = io.StringIO(), io.StringIO()
        out.isatty = err.isatty = lambda: tty
        env = {'TERM': term, **({'NO_COLOR': ''} if no_color else {})}
        with patch.dict('os.environ', env, clear=True), patch('core.applications.cli.main.bootstrap', return_value=self.runtime), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(['oura', 'sync', '--mode', 'range', '--start', '2026-01-01', '--end', '2026-01-23',
                         '--items', 'daily_activity', *extra])
        return code, out.getvalue(), err.getvalue()

    def test_every_attempt_precedes_http_and_every_saved_page_follows_persistence(self):
        self.bind()
        events, responses, saved_counts = [], self.responses(), []
        def transport(url, **kw):
            self.assertEqual(events[-1].phase, 'request_started')
            return responses.pop(0)
        self.link.transport = transport
        def receive(event):
            if event.phase == 'page_committed':
                saved_counts.append((event.received, len(list(self.runtime.archive.scan(self.connection)))))
            events.append(event)
        result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-24',
                                   items=['daily_activity'], progress=receive)
        self.assertEqual(result['status'], 'succeeded', result)
        starts = [e for e in events if e.phase == 'request_started']
        self.assertEqual([e.attempt for e in starts], [1, 2, 1, 1])
        self.assertEqual([e.page for e in starts], [1, 1, 2, 1])
        self.assertEqual(sum(e.received for e in events if e.phase == 'page_committed'), 2)
        self.assertEqual(saved_counts, [(1, 1), (1, 2), (0, 3)])
        self.assertEqual(sum(e.phase == 'request_retry' for e in events), 1)
        from dataclasses import asdict
        serialized = json.dumps([asdict(e) for e in events])
        for private in ('private-cursor', 'private-source-one', 'synthetic-access', 'synthetic-secret', 'next_token', 'payload'):
            self.assertNotIn(private, serialized)

    def test_default_cli_reports_requests_and_human_summary_without_json(self):
        self.bind()
        responses = self.responses()
        self.link.transport = lambda *a, **kw: responses.pop(0)
        code, out, err = self.cli()
        self.assertEqual(code, 0, out + err)
        self.assertIn('SUCCEEDED', out)
        self.assertIn('daily_activity', out)
        self.assertIn('Received records: 2', out)
        self.assertIn('Integrated revisions: 2', out)
        self.assertEqual(err.count('Downloading'), 4)
        self.assertIn('Retrying', err)
        self.assertEqual(err.count('Saved page'), 3)
        self.assertIn('HTTP 200', err)
        self.assertIn('bytes', err)
        self.assertNotIn('"ok"', out)
        self.assertNotIn('\x1b[', out + err)
        for private in ('private-cursor', 'private-source-one', 'synthetic-access', 'synthetic-secret'):
            self.assertNotIn(private, out + err)

    def test_json_mode_keeps_structured_result_and_no_terminal_progress(self):
        self.bind()
        self.link.transport = lambda *a, **kw: self.page()
        code, out, err = self.cli('--json')
        self.assertEqual(code, 0, out)
        result = json.loads(out)['result']
        self.assertEqual(result['status'], 'succeeded')
        item, = result['items']
        self.assertEqual((item['collection_status'], item['integration_status']), ('succeeded', 'succeeded'))
        self.assertEqual(item['collected_through'], item['integrated_through'])
        self.assertEqual(item['collected_through'], '2026-01-24')
        self.assertEqual(err, '')

    def test_broken_progress_stream_does_not_prevent_cli_sync(self):
        self.bind()
        calls = []
        self.link.transport = lambda *a, **kw: (calls.append(True) or self.page())
        class BrokenStream(io.StringIO):
            def write(self, value): raise BrokenPipeError()
        out = io.StringIO()
        with patch('core.applications.cli.main.bootstrap', return_value=self.runtime), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(BrokenStream()):
            code = main(['oura', 'sync', '--start', '2026-01-01', '--end', '2026-01-01', '--items', 'daily_activity'])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn('SUCCEEDED', out.getvalue())
        self.assertEqual(len(calls), 1)

    def test_partial_integration_is_distinct_from_successful_collection(self):
        self.bind()
        self.link.transport = lambda *a, **kw: self.page([{'id': 'synthetic', 'day': '2026-01-01'}])
        self.runtime.engine.integrators['oura'].integrate = lambda *_: (_ for _ in ()).throw(HealthError('MAPPING_FAILED', 'Synthetic mapping failure'))
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertIn('PARTIAL', out)
        self.assertIn('Pending revisions: 1', out)
        self.assertIn('MAPPING_FAILED', out)
        self.assertRegex(out, r'(?m)^daily_activity\s+SUCCEEDED\s+PENDING\s')
        self.assertIn('Integration: PENDING | pending 1', err)

    def test_platform_refusal_has_failed_human_summary_and_safe_error(self):
        self.bind()
        self.link.transport = lambda *a, **kw: RawResponse(403, {}, b'private-response-body')
        code, out, err = self.cli()
        self.assertEqual(code, 1)
        self.assertIn('OURA SYNC | FAILED', out)
        self.assertIn('OURA_RESOURCE_FORBIDDEN', out)
        self.assertIn('HTTP 403', err)
        self.assertRegex(out, r'(?m)^daily_activity\s+FAILED\s+NOT RUN\s')
        self.assertIn('Integration: NOT RUN | pending 0', err)
        self.assertNotIn('Retrying', err)
        self.assertNotIn('private-response-body', out + err)

    def test_collection_failure_preserves_success_of_committed_integration(self):
        self.bind()
        responses = iter([self.page([{'id': 'example', 'day': '2026-01-01'}], 'next'),
                          RawResponse(403, {}, b'')])
        self.link.transport = lambda *args, **kwargs: next(responses)
        code, out, err = self.cli('--json')
        self.assertEqual((code, err), (1, ''))
        result = json.loads(out)['result']
        self.assertEqual(result['status'], 'partial')
        item, = result['items']
        self.assertEqual((item['collection_status'], item['integration_status']), ('failed', 'succeeded'))
        self.assertEqual({error['stage'] for error in item['errors']}, {'collection'})
        self.assertEqual(item['pending_projections'], 0)
        self.assertEqual(len(self.ops.health.query(entity='daily_activity').records), 1)

    def test_mixed_page_outcomes_keep_pending_work_and_stage_errors_visible(self):
        self.bind()
        responses = iter([
            self.page([{'id': 'first', 'day': '2026-01-01', 'steps': 17}], 'second-page'),
            self.page([{'id': 'second', 'day': '2026-01-02', 'steps': 23}], 'third-page'),
            RawResponse(403, {}, b''),
        ])
        self.link.transport = lambda *args, **kwargs: next(responses)
        integrator = self.runtime.engine.integrators['oura']
        original = integrator.integrate

        def integrate(revision, context):
            if revision.upstream_id == 'second':
                raise HealthError('MAPPING_FAILED', 'Synthetic mapping failure')
            return original(revision, context)

        events = []
        with patch.object(integrator, 'integrate', integrate):
            result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-03',
                                       items=['daily_activity'], progress=events.append)
        item, = result['items']
        self.assertEqual((result['status'], result['applied']), ('partial', 1))
        self.assertEqual((item['collection_status'], item['integration_status']), ('failed', 'pending'))
        self.assertEqual((item['pages'], item['received'], item['pending_projections']), (2, 2, 1))
        self.assertEqual({(e['stage'], e['code']) for e in item['errors']},
                         {('collection', 'OURA_RESOURCE_FORBIDDEN'), ('integration', 'MAPPING_FAILED')})
        self.assertIsNone(item['collected_through'])
        self.assertIsNone(item['integrated_through'])
        finished, = (event for event in events if event.phase == 'resource_finished')
        self.assertEqual((finished.collection_status, finished.integration_status, finished.pending),
                         ('failed', 'pending', 1))
        records = self.ops.health.query(entity='daily_activity').records
        self.assertEqual([record.payload.steps for record in records], [17])

    def test_archived_page_is_authenticated_once_per_sync_or_recovery(self):
        import fcntl
        from core.adapters.link.oura.channel_store import decode_resource

        self.bind()
        self.link.transport = lambda *args, **kwargs: self.page([{'id': 'example', 'day': '2026-01-01'}])
        archive = self.runtime.archive

        def decode_without_writer_lock(*args):
            with (self.runtime.paths.data / 'writer.lock').open('r+b') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return decode_resource(*args)

        with patch.object(archive, '_decode_full', wraps=archive._decode_full) as decode:
            with patch('core.adapters.link.oura.channel_store.decode_resource', decode_without_writer_lock):
                result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-02',
                                           items=['daily_activity'])
            self.assertEqual(result['status'], 'succeeded')
            sync_reads = decode.call_count
            decode.reset_mock()
            with patch('core.adapters.link.oura.channel_store.decode_resource',
                       side_effect=AssertionError('A committed page should reuse its receipt')):
                recovery = self.ops.sync.recover()
            self.assertEqual(recovery['status'], 'succeeded')
            self.assertEqual(decode.call_count, 1)
        self.assertEqual(sync_reads, 1)
        path, = archive.evidence_paths(self.connection)
        path.write_bytes(b'tampered synthetic ciphertext')
        self.assertEqual(self.ops.sync.recover()['errors'][0]['code'], 'ARCHIVE_INVALID')

    def test_recovery_authenticates_orphan_and_committed_pages_once(self):
        from core.adapters.link.oura.channel_store import decode_resource

        self.bind()
        responses = iter([
            self.page([{'id': 'first', 'day': '2026-01-01', 'steps': 17}], 'second-page'),
            self.page([{'id': 'second', 'day': '2026-01-02', 'steps': 23}]),
        ])
        self.link.transport = lambda *args, **kwargs: next(responses)
        store = self.link.channel_store()
        original_ingest = store.ingest

        def interrupt_after_second_archive(connection, batch, **options):
            if len(list(self.runtime.archive.evidence_paths(connection))) == 2:
                raise KeyboardInterrupt()
            return original_ingest(connection, batch, **options)

        with patch.object(store, 'ingest', interrupt_after_second_archive):
            with self.assertRaises(KeyboardInterrupt):
                self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-03', items=['daily_activity'])
        self.assertEqual([record.payload.steps for record in self.ops.health.query(entity='daily_activity').records],
                         [17])
        archive = self.runtime.archive
        paths = set(archive.evidence_paths(self.connection))
        self.assertEqual(len(paths), 2)
        with (patch.object(archive, '_decode_full', wraps=archive._decode_full) as authenticate,
              patch('core.adapters.link.oura.channel_store.decode_resource', wraps=decode_resource) as decode,
              patch.object(self.link, 'transport', side_effect=AssertionError('Recovery must be offline'))):
            result = self.ops.sync.recover()
        self.assertEqual((result['status'], result['applied']), ('succeeded', 1))
        self.assertEqual(Counter(call.args[0] for call in authenticate.call_args_list),
                         {path: 1 for path in paths})
        self.assertEqual([call.args[1]['steps'] for call in decode.call_args_list], [23])
        snapshot = self.ops.health.query(entity='daily_activity')
        self.assertEqual(sorted(record.payload.steps for record in snapshot.records), [17, 23])
        coverage, = snapshot.coverage['channels']
        self.assertEqual((coverage['collected_through'], coverage['integrated_through']), ('2026-01-03', '2026-01-03'))
        self.assertEqual(store.pending_count(self.connection), 0)

    def test_validation_error_is_readable_without_json(self):
        self.bind()
        code, out, err = self.cli('--items', 'unsupported-resource')
        self.assertEqual(code, 1)
        self.assertIn('INVALID_ITEMS', out)
        self.assertNotIn('"ok"', out)
        self.assertNotIn('Downloading', err)

    def test_self_owner_is_resolved_in_progress_header(self):
        self.bind()
        self.link.transport = lambda *a, **kw: self.page()
        code, out, err = self.cli('--account', 'self')
        self.assertEqual(code, 0, out)
        self.assertIn('Owner: ' + self.connection.account_id, err)
        self.assertNotIn('Owner: self', err)

    def test_color_uses_foreground_and_background_and_respects_no_color(self):
        self.bind()
        self.link.transport = lambda *a, **kw: self.page()
        code, out, err = self.cli(tty=True)
        self.assertEqual(code, 0)
        self.assertIn('\x1b[', out + err)
        self.assertRegex(out + err, r'\x1b\[[0-9;]*4[0-7][0-9;]*m')
        code, out, err = self.cli(tty=True, no_color=True)
        self.assertEqual(code, 0)
        self.assertNotIn('\x1b[', out + err)
        code, out, err = self.cli(tty=True, term='dumb')
        self.assertEqual(code, 0)
        self.assertNotIn('\x1b[', out + err)

    def test_observer_failure_does_not_change_sync_or_retry_http(self):
        self.bind()
        calls, observed = [], []
        self.link.transport = lambda *a, **kw: (calls.append(True) or self.page())
        def fail(event):
            observed.append(event)
            raise RuntimeError('Broken output stream')
        result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-02',
                                   items=['daily_activity'], progress=fail)
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(observed), 1)

    def test_mid_request_and_post_commit_observer_failures_do_not_affect_sync(self):
        self.bind()
        for phase in ('request_started', 'page_committed'):
            with self.subTest(phase=phase):
                calls, observed = [], []
                self.link.transport = lambda *a, **kw: (calls.append(True) or self.page([
                    {'id': 'synthetic-observer', 'day': '2026-01-01', 'steps': 10}]))
                def fail(event):
                    observed.append(event.phase)
                    if event.phase == phase:raise OSError('Synthetic broken observer')
                result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-02',
                    items=['daily_activity'], progress=fail)
                self.assertEqual(result['status'], 'succeeded', result)
                self.assertEqual(observed[-1], phase)
                self.assertEqual(len(calls), 1)
                self.assertEqual(result['items'][0]['pending_projections'], 0)

    def test_unexpected_transport_error_is_reported_without_exception_details(self):
        self.bind()
        events = []
        self.link.transport = lambda *a, **kw: (_ for _ in ()).throw(ValueError('private-exception-content'))
        result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-02',
                                   items=['daily_activity'], progress=events.append)
        self.assertEqual(result['status'], 'failed', result)
        self.assertTrue(any(e.phase == 'request_failed' and e.error_code == 'OURA_REQUEST_FAILED' for e in events))
        self.assertNotIn('private-exception-content', str(events) + str(result))

    def test_interrupt_has_sync_message_and_exit_130(self):
        self.bind()
        self.link.transport = lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt())
        code, out, err = self.cli()
        self.assertEqual(code, 130)
        self.assertIn('Interrupted', out + err)
        self.assertNotIn('OAUTH_CANCELLED', out + err)
        self.assertNotIn('"ok"', out)

    def test_json_interrupt_retains_machine_format_and_sync_exit_code(self):
        self.bind()
        self.link.transport = lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt())
        code, out, err = self.cli('--json')
        self.assertEqual(code, 130)
        self.assertEqual(json.loads(out)['error']['code'], 'SYNC_INTERRUPTED')
        self.assertEqual(err, '')

    def test_request_failure_and_window_split_are_reported(self):
        self.bind()
        responses = [HealthError('OURA_PAGE_TOO_LARGE', 'Synthetic oversized response', retryable=True), self.page(), self.page()]
        events = []
        def transport(*a, **kw):
            result = responses.pop(0)
            if isinstance(result, Exception): raise result
            return result
        self.link.transport = transport
        result = self.ops.sync.run(source='oura', start='2026-01-01', end='2026-01-03',
                                   items=['daily_activity'], progress=events.append)
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual(sum(e.phase == 'request_started' for e in events), 3)
        self.assertTrue(any(e.phase == 'request_failed' and e.error_code == 'OURA_PAGE_TOO_LARGE' for e in events))
        self.assertTrue(any(e.phase == 'window_split' for e in events))

    def test_events_are_delivered_outside_channel_commit_guard(self):
        from contextlib import contextmanager
        self.bind()
        guarded = False
        observations = []
        @contextmanager
        def guard():
            nonlocal guarded
            guarded = True
            try: yield
            finally: guarded = False
        self.link.transport = lambda *a, **kw: self.page()
        list(self.link.collect(self.connection, 'daily_activity', '2026-01-01', '2026-01-02', 'date', 'UTC',
            'synthetic-progress-run', guard, progress=lambda event: observations.append((event.phase, guarded))))
        self.assertTrue(observations)
        self.assertTrue(all(not held for _, held in observations))


class LegacyAdapterProgressTests(unittest.TestCase):
    from test_oura_sync import ChannelSyncTests
    setUp = ChannelSyncTests.setUp

    def test_old_collect_signature_still_works_with_engine_progress(self):
        events = []
        result = self.ops.sync.run(account_id=self.owner.account_id, source='oura',
            start='2026-01-01', end='2026-01-02', items=['daily_activity'], progress=events.append)
        self.assertEqual(result['status'], 'succeeded', result)
        self.assertEqual(result['items'][0]['received'], 1)
        self.assertEqual([event.phase for event in events], ['sync_started', 'resource_started', 'resource_finished'])
