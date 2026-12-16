"""Frozen HTTP and public-read oracles. See evaluation-cases-v1 for launch glue."""
import base64
from contextlib import ExitStack
from hashlib import md5, sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

from cryptography.fernet import Fernet

from core.bootstrap import bootstrap
from core.language.models import HealthError


class Keys:
    demo_only = False
    available = True

    def __init__(self):
        self.values = {}

    def get(self, connection_id, *, create=False):
        if self.available:
            if create:
                self.values.setdefault(connection_id, Fernet.generate_key())
            if connection_id in self.values:
                return self.values[connection_id]
        raise HealthError('KEY_UNAVAILABLE', 'Synthetic key unavailable')


def uid():
    return str(uuid4())


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


START = '2026-12-01T00:00:00+08:00'
END = '2026-12-02T00:00:00+08:00'
TIME = dict(kind='time', start=START, end=END, timezone='Asia/Shanghai', read_visibility='unknown')
Q = 'HKQuantityTypeIdentifier'
SLEEP = 'HKCategoryTypeIdentifierSleepAnalysis'
MARK = 'synthetic-雪-private'
MIB = 1024 ** 2


def sample(value=12.5, unit='count', **changes):
    data = dict(quantity=dict(value=value, unit=unit), aggregation_style='cumulative', count=1)
    record = dict(operation='upsert', uuid=uid(), start_date=START,
                  end_date='2026-12-01T01:00:00+08:00', device=None,
                  source_revision={'source': {'bundle_identifier': 'example.synthetic'}},
                  metadata={'test': [MARK, None, 0, False]}, data=data)
    return dict(record, **changes)


def page(*records, terminal=True, kind='quantity', name=Q+'StepCount', selection=TIME):
    return dict(schema_version=1, resource=dict(kind=kind, type_identifier=name),
                selection=selection, terminal=terminal, records=list(records))


class Entry(unittest.TestCase):
    def test_C01(self):
        with tempfile.TemporaryDirectory() as root:
            proc = subprocess.run([sys.executable, '-B', '-m', 'core', '--runtime-dir', root,
                                   'apple-health', 'serve', '--help'],
                                  capture_output=True, timeout=20)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(b'serve', proc.stdout)


class Service(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.keys = Keys()
        self.rt = bootstrap(self.root, key_store=self.keys)
        self.actor = self.rt.operations().accounts.create('Actor').account_id
        self.ops = self.rt.operations(self.actor)
        self.a, self.b = [self.ops.accounts.create(n).account_id for n in ('Alpha', 'Beta')]
        self.glue = runpy.run_path(os.getenv('AH_FIXTURE', str(Path(__file__).with_name('launcher.py'))))
        self.tokens = []
        self.launch()

    def launch(self):
        self.port, self.token = self.stack.enter_context(self.glue['serve'](self.rt, self.actor))
        self.tokens.append(self.token)

    def http(self, method, path, body=None, status=200, code=None, headers=None, token=None):
        h = {'Content-Type': 'application/json'}
        if token != '':
            h['Authorization'] = 'Bearer ' + (token or self.token)
        if body is not None and method == 'PUT':
            h['X-Body-MD5'] = md5(body).hexdigest()
        h.update(headers or {})
        c = HTTPConnection('127.0.0.1', self.port, timeout=30)
        try:
            c.request(method, '/v1/apple-health'+path, body,
                      {k: v for k, v in h.items() if v is not None})
            r = c.getresponse()
            raw = r.read()
            self.assertEqual(r.status, status)
            self.assertEqual(r.headers.get_content_type(), 'application/json')
        finally:
            c.close()
        result = json.loads(raw.decode())
        for secret in [MARK, 'synthetic.apple.', *self.tokens]:
            self.assertNotIn(secret, json.dumps(result, ensure_ascii=False))
        self.assertIs(result['ok'], status < 400)
        if status < 400:
            return result['data']
        e = result['error']
        self.assertEqual(set(e), {'code', 'message', 'retryable'})
        self.assertTrue(e['code'] and e['message'] and e['message'].isascii())
        if code:
            self.assertEqual(e['code'], code)
        self.assertIs(e['retryable'], status == 503 or e['code'] == 'LEASE_BUSY')

    def bind(self, owner=None, identity='a', status=201):
        owner = owner or self.a
        d = self.http('POST', '/account-bindings',
                      encode(dict(account_id=owner, apple_user_id='synthetic.apple.'+identity)),
                      status, 'BINDING_CONFLICT' if status == 409 else None)
        if d:
            self.assertEqual((d['account_id'], d['status']), (owner, 'bound'))
            conn, = [x for x in self.ops.connections.list(account_id=owner)
                     if x.connection_id == d['connection_id']]
            self.assertEqual((conn.account_id, conn.source), (owner, 'apple_health'))
            return conn

    def path(self, stream, owner=None):
        return f'/accounts/{owner or self.a}/streams/{stream}'

    def put(self, p, stream=None, n=0, owner=None, status=200, **kw):
        stream = stream or uid()
        raw = p if isinstance(p, bytes) else encode(p)
        d = self.http('PUT', self.path(stream, owner)+f'/pages/{n}', raw, status, **kw)
        if status >= 400:
            return
        self.assertEqual((d['account_id'], d['stream']['stream_id']), (owner or self.a, stream))
        receipt = d['page']
        self.assertEqual(receipt['ordinal'], n)
        self.assertTrue(receipt['page_id'])
        self.assertEqual(receipt['collection']['status'], 'accepted')
        i = receipt['integration']
        self.assertIsInstance(i['errors'], list)
        if status == 200:
            self.assertEqual((i['status'], i['pending_revisions']), ('complete', 0))
        return d

    def rows(self, entity='step_count', owner=None):
        owner = owner or self.a
        rows = self.ops.health.query(account_id=owner, entity=entity).records
        self.assertTrue(all(x.account_id == owner for x in rows))
        return rows

    def evidence(self, conn):
        return {b.archive_id: self.rt.archive.read_evidence(b, conn)
                for b in self.rt.archive.batches(conn)}

    def test_C02(self):
        for token in ('', 'bad'):
            self.http('GET', '/accounts', status=401, code='PAIRING_REQUIRED', token=token)
        d = self.http('GET', '/accounts')
        self.assertIsNone(d['bound_account_id'])
        self.assertEqual({x['account_id'] for x in d['accounts']}, {self.actor, self.a, self.b})
        for x in d['accounts']:
            self.assertEqual(set(x), {'account_id', 'display_name', 'status'})
            self.assertEqual(x['status'], 'active')
        c = self.http('GET', '/capabilities')
        self.assertEqual((c['api_version'], c['page_schema_versions'], c['body_checksum']),
                         (1, [1], 'md5'))
        self.assertEqual(c['limits'], dict(max_body_bytes=8*MIB, max_page_records=500,
                                           max_record_bytes=64*MIB, max_record_parts=32))
        self.assertLessEqual(set('quantity category correlation workout workout_route heartbeat_series '
                                 'electrocardiogram audiogram clinical attachment activity_summary '
                                 'characteristic sample'.split()), set(c['resource_kinds']))
        self.assertLessEqual({Q+'StepCount', SLEEP}, set(c['integrated_type_identifiers']))
        conn = self.bind()
        self.assertEqual(self.bind(status=200).connection_id, conn.connection_id)
        self.assertEqual(self.http('GET', '/accounts')['bound_account_id'], self.a)
        self.bind(self.b, 'b', 409)
        self.launch()
        self.bind(self.b, 'a', 409)
        self.bind(self.a, 'other', 409)

    def test_C03(self):
        conn = self.bind()
        s = uid()
        p = encode(page(sample()))
        before = self.evidence(conn)
        for digest, suffix in [(None, 'MISSING'), ('A'*32, 'INVALID'),
                               (md5(p+b' ').hexdigest(), 'MISMATCH')]:
            self.put(p, s, status=400, code='BODY_MD5_'+suffix, headers={'X-Body-MD5': digest})
        self.put(p, s, token='bad', status=401)
        self.put(p, s, owner=self.b, status=403, code='ACCOUNT_SCOPE')
        self.put(p, s, owner='self', status=403)
        self.http('PUT', f'/streams/{s}/pages/0', p, 404)
        self.put(p, s, headers={'Content-Encoding': 'gzip'}, status=415)
        self.put(p, s, headers={'Content-Type': 'text/plain'}, status=415)
        self.assertEqual(self.evidence(conn), before)
        self.assertFalse(self.rows())
        self.http('GET', self.path(s), status=404, code='STREAM_NOT_FOUND')
        for bad in [b'{', b'"\xff"', b'{"a":{"b":1,"b":2}}', b'{"a":NaN}']:
            self.put(bad, s, status=400)
            self.assertIn(bad, [v[0] for v in self.evidence(conn).values()])
        self.assertFalse(self.rows())
        self.put(p, s)
        row, = self.rows()
        selected = self.ops.health.explain(row.entity_id, account_id=self.a)
        self.assertEqual(selected['source']['source'], 'apple_health')
        raw, ctx = self.evidence(conn)[selected['archive_id']]
        self.assertEqual(raw, p)
        self.assertIn(s, str(ctx))
        self.assertIn('acquisition_sequence', ctx)
        links = self.ops.integration.related(account_id=self.a, entity_id=row.entity_id)
        self.assertEqual(links['channel_record']['account_id'], self.a)
        reverse = self.ops.integration.related(account_id=self.a,
                                               channel_record_id=selected['channel_record_id'])
        self.assertEqual([r['entity_id'] for r in reverse['records']], [row.entity_id])
        with self.assertRaises(HealthError):
            self.ops.integration.related(account_id=self.b, entity_id=row.entity_id)

    def test_C04(self):
        self.bind()
        s = uid()
        p = page(sample(), terminal=False)
        self.put(p, s, 1, status=409)
        first = self.put(p, s)
        self.assertEqual(first['stream']['state'], 'open')
        self.assertIs(first['page']['duplicate'], False)
        self.assertEqual(first['page']['collection'], dict(status='accepted', accepted_records=1,
                                                           new_revisions=1, awaiting_parts=False))
        self.assertEqual(first['page']['integration']['confirmed_revisions'], 1)
        self.put(page(), status=409)
        self.put(encode(p)+b' ', s, status=409)
        self.put(page(name=Q+'Height'), s, 1, status=409)
        self.put(page(selection=dict(TIME, end='2026-12-03T00:00:00+08:00')), s, 1, status=409)
        self.put(page(), s, 2, status=409)
        self.assertEqual(self.http('GET', self.path(s))['stream']['next_ordinal'], 1)
        done = self.put(page(), s, 1)['stream']
        self.assertEqual((done['state'], done['next_ordinal'], done['integration_state']),
                         ('completed', 2, 'complete'))
        replay = self.put(p, s)['page']
        self.assertEqual(replay, dict(first['page'], duplicate=True))
        self.put(page(), s, 2, status=409)
        self.http('POST', self.path(s)+'/abandon', status=409)
        self.put(page())
        self.ops.sync.recover(account_id=self.a)
        self.assertEqual([r.payload.count for r in self.rows()], [12.5])

    def test_C05(self):
        self.bind()
        s, r = uid(), sample()
        for bad in [dict(r, uuid='x'), dict(r, start_date='2026-02-30T00:00:00Z'),
                    dict(r, end_date='2026-12-01T01:00:00'), dict(r, operation='replace'),
                    dict(r, data=sample(8)['data'])]:
            self.put(page(r, bad), s, status=422)
            self.assertFalse(self.rows())
        self.put(page(*[sample() for _ in range(501)]), s, status=422)
        valid = encode(page(*[sample() for _ in range(500)])).ljust(8*MIB)
        self.put(valid+b' ', s, status=413)
        self.put(valid, s)
        self.assertEqual(len(self.rows()), 500)

    def test_C06(self):
        a = self.bind()
        ta = self.token
        r, s = sample(0), uid()
        p = page(r)
        self.put(p, s)
        self.launch()
        b = self.bind(self.b, 'b')
        other = page(dict(r, data=sample(9)['data']))
        receipt = self.put(other, s, owner=self.b)['page']
        snapshot = self.evidence(b)
        self.assertIn(encode(other), [v[0] for v in snapshot.values()])
        self.assertIn(encode(p), [v[0] for v in self.evidence(a).values()])
        x, = self.rows()
        y, = self.rows(owner=self.b)
        self.assertNotEqual(x.entity_id, y.entity_id)
        self.assertEqual((x.payload.count, y.payload.count), (0, 9))
        self.assertFalse(self.rows(owner='self'))
        delete = page(dict(operation='delete', uuid=r['uuid'].upper()))
        self.put(delete, owner=self.b, token=ta, status=403)
        self.put(delete, token=ta)
        self.put(p, s, token=ta)
        self.ops.sync.recover(account_id=self.a)
        self.ops.integration.reintegrate(account_id=self.a, connection_id=a.connection_id)
        self.assertFalse(self.rows())
        self.ops.data.purge_connection(a.connection_id, account_id=self.a)
        self.put(p, token=ta, status=403)
        self.assertEqual(self.evidence(b), snapshot)
        self.assertEqual(self.rows(owner=self.b), (y,))
        self.assertEqual(self.put(other, s, owner=self.b)['page'], dict(receipt, duplicate=True))

    def quantity(self, name, value, unit, when=START):
        r = sample(value, unit, start_date=when, end_date=when)
        r['data']['aggregation_style'] = 'discreteArithmetic'
        self.put(page(r, name=Q+name))
        return r

    def test_C07(self):
        self.bind()
        mass = self.quantity('BodyMass', 72, 'kg', '2026-12-01T09:00:00+08:00')
        self.quantity('BodyMass', 69, 'kg')
        fields = dict(weight_kg=72)
        for name, value, unit, key, expected in [
                ('Height', 175, 'cm', 'height_m', 1.75),
                ('BodyMassIndex', 20, 'count', 'body_mass_index', 20),
                ('BodyFatPercentage', 0.23, '%', 'body_fat_ratio', 0.23),
                ('LeanBodyMass', 52, 'kg', 'lean_body_mass_kg', 52),
                ('WaistCircumference', 80, 'cm', 'waist_circumference_m', 0.8)]:
            self.quantity(name, value, unit)
            fields[key] = expected
            d = self.ops.health.profile(account_id=self.a)
            self.assertEqual(d['account_id'], self.a)
            for k, v in fields.items():
                self.assertAlmostEqual(d['profile'][k], v)
                self.assertTrue(d['fields'][k]['observed_at'])
        self.assertEqual(sorted(x.payload.weight_kg for x in self.rows('body_weight')), [69, 72])
        self.assertEqual(len(self.rows('body_height')), 1)
        self.put(page(dict(operation='delete', uuid=mass['uuid']), name=Q+'BodyMass'))
        fields['weight_kg'] = 69
        for k, v in fields.items():
            self.assertAlmostEqual(self.ops.health.profile(account_id=self.a)['profile'][k], v)
        self.assertIsNone(self.ops.health.profile()['profile']['weight_kg'])

    def test_C08(self):
        self.bind()
        bed = sample(data={'value': 0})
        stage = sample(data={'value': 3}, start_date='2026-12-01T00:10:00+08:00',
                       end_date='2026-12-01T00:40:00+08:00')

        def send(record):
            self.put(page(record, kind='category', name=SLEEP))

        send(bed)
        event, = self.rows('sleep')
        send(stage)
        updated, = self.rows('sleep')
        child, = self.rows('sleep_stage_interval')
        self.assertEqual(event.entity_id, updated.entity_id)
        self.assertEqual((child.payload.stage, child.payload.offset_seconds), ('core', 600))
        self.assertIn(child.entity_id, updated.payload.stage_ids)
        p = updated.payload
        self.assertEqual((p.in_bed_seconds, p.observed_asleep_seconds, p.total_sleep_seconds),
                         (3600, 1800, None))
        send(dict(stage, start_date=START, end_date=bed['end_date']))
        whole, = self.rows('sleep')
        self.assertEqual((whole.entity_id, whole.payload.total_sleep_seconds), (event.entity_id, 3600))
        send(dict(operation='delete', uuid=bed['uuid']))
        self.assertFalse(self.rows('sleep'))
        orphan, = self.rows('sleep_stage_interval')
        self.assertIsNone(orphan.payload.offset_seconds)

    def test_C09(self):
        self.bind()
        for name, value, unit, entity, field, expected in [
                ('HeartRate', 70, 'count/min', 'heart_rate', 'bpm', 70),
                ('HeartRateVariabilitySDNN', 45, 'ms', 'heart_rate_variability', 'value_ms', 45),
                ('OxygenSaturation', .98, '%', 'oxygen_saturation', 'ratio', .98),
                ('RespiratoryRate', 15, 'count/min', 'respiratory_rate', 'breaths_per_minute', 15),
                ('BodyTemperature', 37, 'degC', 'body_temperature', 'celsius', 37)]:
            with self.subTest(name=name):
                self.quantity(name, value, unit)
                row, = self.rows(entity)
                self.assertAlmostEqual(getattr(row.payload, field), expected)
        self.assertEqual(self.rows('heart_rate_variability')[0].payload.method, 'sdnn')
        for name in ('ActiveEnergyBurned', 'BasalEnergyBurned'):
            self.put(page(sample(10, 'kcal'), name=Q+name))
        self.assertEqual(sorted((x.payload.kind, x.payload.kcal) for x in self.rows('energy_expenditure')),
                         [('active', 10), ('basal', 10)])
        self.put(page(sample(120, 'm'), name=Q+'DistanceWalkingRunning'))
        dist, = self.rows('activity_distance')
        self.assertEqual((dist.payload.meters, dist.payload.kind), (120, 'walking_or_running'))
        d = self.put(page(sample(data={'future': [None, 0, MARK]}), kind='sample', name='HKFuture'))
        self.assertEqual(d['page']['integration']['confirmed_revisions'], 1)

    def test_C10(self):
        self.bind()
        s = uid()
        raw = encode(sample(metadata={'padding': 'x'*(8*MIB), 'marker': MARK}))
        digest = sha256(raw).hexdigest()
        chunks = [raw[:5*MIB], raw[5*MIB:]]

        def part(index, total=2, checksum=digest, terminal=False):
            p = page(terminal=terminal)
            del p['records']
            p['record_part'] = self.glue['part'](
                index, total, checksum, base64.b64encode(chunks[index]).decode())
            return p

        self.put(part(0, 33), s, status=422)
        first = self.put(part(0), s, status=202)['page']
        self.assertTrue(first['collection']['awaiting_parts'])
        self.assertEqual(first['collection']['accepted_records'], 0)
        self.assertEqual(first['integration']['status'], 'waiting_for_parts')
        self.assertEqual(self.put(part(0), s, status=202)['page'], dict(first, duplicate=True))
        self.put(page(), s, 1, status=422)
        self.put(part(1, checksum='0'*64, terminal=True), s, 1, status=422)
        self.assertFalse(self.rows())
        self.put(part(1, terminal=True), s, 1)
        self.assertEqual([x.payload.count for x in self.rows()], [12.5])
        s = uid()
        self.put(part(0), s, status=202)
        for _ in range(2):
            state = self.http('POST', self.path(s)+'/abandon')['stream']
            self.assertEqual((state['state'], state['next_ordinal']), ('abandoned', 1))
            self.assertNotEqual(state['integration_state'], 'waiting_for_parts')
        self.put(part(1, terminal=True), s, 1, status=409)

    def test_C11(self):
        conn = self.bind()
        s, p = uid(), page(sample())
        with self.rt.repository.connect() as db:
            db.execute("""CREATE TRIGGER fail_core BEFORE INSERT ON unified_records
                       BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END""")
        d = self.put(p, s, status=202)
        i = d['page']['integration']
        self.assertEqual((i['status'], i['confirmed_revisions'], i['pending_revisions']),
                         ('pending', 0, 1))
        self.assertTrue(i['errors'])
        self.assertEqual(d['stream']['integration_state'], 'pending')
        self.assertIn(encode(p), [v[0] for v in self.evidence(conn).values()])
        self.assertFalse(self.rows())
        with self.rt.repository.connect() as db:
            db.execute('DROP TRIGGER fail_core')
        reopened = bootstrap(self.root, key_store=self.keys).operations(self.actor)
        reopened.sync.recover(account_id=self.a)
        row, = self.rows()
        replay = self.put(p, s)['page']
        self.assertTrue(replay['duplicate'])
        self.assertEqual(replay['page_id'], d['page']['page_id'])
        self.assertEqual(replay['integration']['confirmed_revisions'], 1)
        reopened.integration.reintegrate(account_id=self.a, connection_id=conn.connection_id)
        self.assertEqual(self.rows()[0].entity_id, row.entity_id)

    def test_C12(self):
        conn = self.bind()
        self.put(page(sample()))
        before = self.evidence(conn)
        keys = self.keys.values.copy()
        self.keys.available = False
        try:
            self.put(page(sample()), status=503, code='KEY_UNAVAILABLE')
        finally:
            self.keys.available = True
        self.assertEqual(keys, self.keys.values)
        self.assertEqual(self.evidence(conn), before)
        self.assertEqual(len(self.rows()), 1)

    def test_C13(self):
        conn = self.bind()
        snapshot = self.evidence(conn)
        raw = encode(page(sample()))
        for lengths in [(), (len(raw), len(raw)), (len(raw), len(raw)+1)]:
            c = HTTPConnection('127.0.0.1', self.port, timeout=10)
            try:
                c.putrequest('PUT', '/v1/apple-health'+self.path(uid())+'/pages/0')
                for size in lengths:
                    c.putheader('Content-Length', str(size))
                c.putheader('Authorization', 'Bearer '+self.token)
                c.putheader('Content-Type', 'application/json')
                c.putheader('X-Body-MD5', md5(raw).hexdigest())
                c.putheader('Connection', 'close')
                c.endheaders(raw)
                r = c.getresponse()
                self.assertEqual(r.status, 400)
                self.assertIs(json.loads(r.read())['ok'], False)
            finally:
                c.close()
        self.assertEqual(snapshot, self.evidence(conn))
        self.assertFalse(self.rows())

    def test_C14(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        self.bind()
        s, raw, gate = uid(), encode(page(sample())), Barrier(2)

        def race():
            c = HTTPConnection('127.0.0.1', self.port, timeout=30)
            try:
                gate.wait(timeout=10)
                c.request('PUT', '/v1/apple-health'+self.path(s)+'/pages/0', raw,
                          {'Authorization': 'Bearer '+self.token, 'Content-Type': 'application/json',
                           'X-Body-MD5': md5(raw).hexdigest()})
                r = c.getresponse()
                d = json.loads(r.read())
                if r.status == 409:
                    self.assertEqual(d['error']['code'], 'LEASE_BUSY')
                    self.assertIs(d['error']['retryable'], True)
                    return None
                self.assertEqual(r.status, 200)
                return d['data']['page']
            finally:
                c.close()

        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(race) for _ in range(2)]
            pages = [p for f in futures if (p := f.result())]
        self.assertEqual(sum(not p['duplicate'] for p in pages), 1)
        again = self.put(raw, s)['page']
        self.assertIs(again['duplicate'], True)
        self.assertEqual({p['page_id'] for p in pages}, {again['page_id']})
        self.assertEqual(len(self.rows()), 1)
