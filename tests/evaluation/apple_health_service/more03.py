from tcp03 import Extra, sample, page, uid, START, END, SLEEP, Q, Store, patch, unittest, encode, hashlib, base64
from core.bootstrap import bootstrap
from core.engine.channel_sync import ChannelSyncService
from core.language.models import HealthError
from core.infrastructure.archive import ArchiveStore

class More(Extra):
    def test_more01(self):
        for table,key,value in [('accounts','account_id',self.actor),('connections','connection_id',self.c.connection_id)]:
            def state(v):
                with self.rt.repository.connect() as db:
                    db.execute(f'update {table} set status=? where {key}=?',(v,value))
            state('inactive')
            self.put(page(sample()),status=403)
            try: self.ops.sync.recover(account_id=self.a)
            except HealthError: pass
            state('active')
            self.assertFalse(self.evidence(self.c))

    def test_more02(self):
        r=sample()
        def snap():
            with self.st.db(self.c) as (db,_):
                a=list(db.iterdump())
            with self.rt.repository.connect() as db:
                b=[list(db.execute('select * from '+n)) for n in ['accounts','channel_integration_receipts','unified_records','profile_fields']]
            return a,b,self.evidence(self.c)
        before=snap()
        self.put(page(r),headers={'X-Body-MD5':None},status=400)
        self.put(page(r),owner=self.b,status=403)
        self.assertEqual(before,snap())
        self.put(page(r))
        for f in self.rt.paths.data.rglob('*'):
            if f.is_file() and 'providers' in f.parts:
                self.assertNotIn('synthetic-雪-private'.encode(),f.read_bytes())
                self.assertNotIn(b'synthetic.apple.a',f.read_bytes())

    def test_more04(self):
        s=uid()
        raw=encode(sample())
        def part(i,chunk,whole=raw):
            p=page(terminal=i==1)
            del p['records']
            p['record_part']=self.glue['part'](i,2,hashlib.sha256(whole).hexdigest(),base64.b64encode(chunk).decode())
            return p
        self.put(part(1,raw[5:]),s,status=422)
        self.put(part(0,raw[:5]),s,status=202)
        self.stack._exit_callbacks.pop()[1](None,None,None)
        self.rt=bootstrap(self.root,key_store=self.keys)
        self.launch()
        self.bind(status=200)
        self.put(part(1,b'bad'),s,1,status=422)
        self.put(part(1,raw[5:]),s,1)
        self.assertEqual(len(self.rows()),1)

    def test_more05(self):
        s=uid()
        with patch.object(ArchiveStore,'write',side_effect=OSError):
            self.put(page(),s,status=503)
        self.assertFalse(self.evidence(self.c))
        self.put(page(),s)
        s=uid()
        self.put(page(sample(),terminal=False),s)
        with patch.object(Store,'ingest',side_effect=OSError):
            self.put(page(sample()),s,1,status=503)
        self.http('POST',self.path(s)+'/abandon')
        for _ in range(2): self.ops.sync.recover(account_id=self.a)
        self.assertEqual(len(self.rows()),1)

    def test_more06(self):
        r=sample()
        self.put(page(r))
        bad=dict(r,device={'name':'x'*17000})
        for _ in range(2):
            d=self.put(page(bad),status=202)
            self.assertEqual(d['page']['integration']['pending_revisions'],1)
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.st.pending_count(self.c),1)
        self.launch()
        b=self.bind(self.b,'b')
        self.put(page(bad),owner=self.b,status=202)
        before=self.st.coverage_entries(b),self.st.pending(b),self.evidence(b)
        self.ops.sync.recover(account_id=self.a)
        self.ops.data.purge_connection(self.c.connection_id,account_id=self.a)
        self.assertEqual(before,(self.st.coverage_entries(b),self.st.pending(b),self.evidence(b)))

    def test_more08(self):
        self.put(page(sample(data={'activity_type':37}),kind='workout',name='HKWorkout'))
        self.assertIsNone(self.rows('workout_session')[0].payload.energy_kcal)
        self.put(page(sample(data={'value':0}),kind='category',name='HKCategoryTypeIdentifierMindfulSession'))
        self.assertEqual(len(self.rows('mindfulness_session')),1)
        self.put(page(sample(data={'members':[]}),kind='correlation',name='HKCorrelationTypeIdentifierBloodPressure'))
        self.assertFalse(self.rows('blood_pressure'))
        r=sample(70,'count/min')
        r['data']['statistic']='mean'
        self.put(page(r,name=Q+'HeartRate'))
        row,=self.rows('heart_rate')
        self.assertEqual(row.payload.mean_bpm,70)
        info=self.ops.health.explain(row.entity_id,account_id=self.a)
        print(row.start,info['fields']['mean_bpm'])
        r=sample(1,'degC',end_date=START)
        r['data']['deviation']=True
        self.put(page(r,name=Q+'BodyTemperature'))
        self.assertFalse(self.rows('body_temperature'))

    def test_more09(self):
        def send(data):
            p=page(kind='characteristic',name='HKCharacteristicTypeIdentifierBloodType',selection={'kind':'snapshot'})
            if data: p['records']=[dict(operation='upsert',observed_at=START,data=data)]
            self.put(p)
        for data in [{'value':1},None,{'state':'unknown'},{'state':'unreadable'}]:
            send(data)
            self.assertEqual(self.ops.health.profile(account_id=self.a)['profile']['blood_type'],'A+')
        self.ops.integration.reintegrate(account_id=self.a,connection_id=self.c.connection_id)
        self.assertEqual(self.ops.health.profile(account_id=self.a)['profile']['blood_type'],'A+')
        send({'value':None})
        self.assertEqual(self.ops.health.profile(account_id=self.a)['fields']['blood_type']['state'],'explicit_null')

    def test_more10(self):
        def send(r): self.put(page(r,kind='category',name=SLEEP))
        def rec(v): return sample(end_date='2026-12-01T01:00:00+07:00',data={'value':v})
        a,b,x=rec(0),rec(0),rec(3)
        send(a)
        send(x)
        self.assertEqual(self.rows('sleep')[0].payload.total_sleep_seconds,7200)
        send(b)
        self.assertFalse(any(r.payload.stage_ids for r in self.rows('sleep')))
        send(dict(operation='delete',uuid=b['uuid']))
        self.assertEqual(self.rows('sleep')[0].payload.total_sleep_seconds,7200)
        send(dict(operation='delete',uuid=x['uuid']))
        self.assertFalse(self.rows('sleep')[0].payload.stage_ids)

if __name__=='__main__': unittest.main()
