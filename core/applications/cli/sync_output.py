"""Human-readable Oura sync progress. Only safe control metadata is displayed."""
import os
import sys
import time


class SyncConsole:
    def __init__(self, *, out=None, err=None):
        self.out = sys.stdout if out is None else out
        self.err = sys.stderr if err is None else err
        self.started = time.monotonic()
        self.requests = self.resources = 0
        self.total = None
        self.new_revisions = None
        self.broken_streams = set()

    def line(self, text='', *, role=None, stream=None):
        stream = self.err if stream is None else stream
        if id(stream) in self.broken_streams:
            return
        text = ''.join(ch if ch.isprintable() else '?' for ch in str(text))
        colors = {'title': '1;37;44', 'resource': '1;30;46', 'request': '1;36',
                  'success': '32', 'warning': '1;33', 'partial': '1;30;43',
                  'error': '1;37;41', 'muted': '2'}
        try:
            if role and stream.isatty() and 'NO_COLOR' not in os.environ and os.environ.get('TERM') != 'dumb':
                text = f'\033[{colors[role]}m{text}\033[0m'
            print(text, file=stream, flush=True)
        except (OSError, ValueError):
            self.broken_streams.add(id(stream))

    def start(self, *, account_id, actor_account_id, mode, start, end, timezone):
        self.line(' OURA SYNC ', role='title')
        self.scope(account_id, actor_account_id, stream=self.err)
        self.line(f'Mode: {mode} | Timezone: {timezone}')
        if start or end:
            rule = 'inclusive date' if end and len(end) == 10 else 'exclusive instant' if end else 'latest'
            self.line(f'Requested: {start or "checkpoint"} -> {end or "latest"} ({rule})')
        else:
            self.line('Requested: checkpoint -> latest')

    def scope(self, owner, caller, *, stream):
        self.line(f'Owner: {owner}', stream=stream)
        if caller != owner:
            self.line(f'Caller: {caller}', stream=stream)

    @staticmethod
    def window(event):
        return 'current snapshot' if event.kind == 'snapshot' else f'[{event.start}, {event.end}) | {event.timezone}'

    def event(self, event):
        if event.phase == 'sync_started':
            self.total = event.total
            self.line(f'Selected resources: {self.total} | Requests run serially', role='muted')
            self.line('Checking pending channel revisions...', role='muted')
        elif event.phase == 'resource_started':
            self.resources += 1
            self.line()
            self.line(f' [{self.resources}/{self.total}] {event.resource} | STARTED ', role='resource')
        elif event.phase == 'request_started':
            self.requests += 1
            self.line(f'  [{self.requests:03d}] Downloading {event.resource} | page {event.page} | attempt {event.attempt}', role='request')
            self.line(f'        Logical window: {self.window(event)}', role='muted')
        elif event.phase == 'request_finished':
            role = 'success' if event.http_status == 200 else 'warning'
            state = 'Downloaded' if event.http_status == 200 else 'Request returned'
            self.line(f'        {state}: HTTP {event.http_status} | {event.bytes_received:,} bytes | {event.elapsed_seconds:.2f}s', role=role)
        elif event.phase == 'request_failed':
            self.line(f'        Request failed: {event.error_code} | {event.elapsed_seconds:.2f}s', role='warning')
        elif event.phase == 'request_retry':
            self.line(f'        Retrying in {event.retry_after:.1f}s', role='warning')
        elif event.phase == 'page_committed':
            self.new_revisions = (self.new_revisions or 0) + event.new_revisions
            self.line(f'        Saved page: {event.received:,} records | {event.new_revisions:,} new channel revisions', role='success')
        elif event.phase == 'window_split':
            self.line(f'  Splitting {event.resource} window at {event.midpoint}: {event.error_code}', role='warning')
        elif event.phase == 'resource_finished':
            role = 'success' if event.collection_status == event.integration_status == 'succeeded' else 'warning'
            self.line(f'  Collection: {event.collection_status.upper()} | received {event.received:,} | '
                      f'Integration: {event.integration_status.replace("_", " ").upper()} | pending {event.pending:,}', role=role)
            if event.error_code:
                self.line(f'  Error: {event.error_code}', role='warning')

    def result(self, response):
        out = self.out
        self.line(stream=out)
        if not response['ok']:
            error = response['error']
            interrupted = error['code'] == 'SYNC_INTERRUPTED'
            self.line(' OURA SYNC | INTERRUPTED ' if interrupted else ' OURA SYNC | FAILED ', role='warning' if interrupted else 'error', stream=out)
            self.line(f'{"Interrupted" if interrupted else "Error"}: {error["code"]} | {error["message"]}', stream=out)
            return
        result = response['result']
        status = result['status']
        self.line(f' OURA SYNC | {status.upper()} ', role={'succeeded': 'title', 'partial': 'partial', 'failed': 'error'}[status], stream=out)
        self.line(f'Operation: {result["operation_id"]}', stream=out)
        self.scope(result['account_id'], result['actor_account_id'], stream=out)
        items = result['items']
        self.line(f'Received records: {sum(item["received"] for item in items):,}', stream=out)
        if self.new_revisions is not None:
            self.line(f'New channel revisions: {self.new_revisions:,}', stream=out)
        self.line(f'Integrated revisions: {result["applied"]:,}', stream=out)
        self.line(f'Pending revisions: {sum(item["pending_projections"] for item in items):,}', stream=out)
        requests = f'{self.requests:,}' if self.requests or not any(item['pages'] for item in items) else 'not reported'
        self.line(f'HTTP requests: {requests} | Elapsed: {time.monotonic() - self.started:.2f}s', stream=out)
        if items:
            self.line(stream=out)
            rows = [['Resource', 'Collection', 'Integration', 'Pages', 'Received', 'Pending']]
            rows.extend([item['name'], item['collection_status'].upper(), item['integration_status'].replace('_', ' ').upper(),
                         f'{item["pages"]:,}', f'{item["received"]:,}', f'{item["pending_projections"]:,}'] for item in items)
            widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
            for i, row in enumerate(rows):
                self.line('  '.join(cell.ljust(width) if column < 3 else cell.rjust(width)
                                    for column, (cell, width) in enumerate(zip(row, widths))),
                          role='muted' if i == 0 else None, stream=out)
            self.line('Received counts include any overlap returned by the API.', role='muted', stream=out)
        for error in result['errors']:
            count = f' ({error["count"]} revisions)' if error.get('count') else ''
            self.line(f'{error.get("resource", "Sync")} / {error.get("stage", "operation")}: '
                      f'{error["code"]}{count} | {error.get("message", "See the error code")}', role='warning', stream=out)
