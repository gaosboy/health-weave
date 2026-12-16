import test_service as t
from unittest.mock import patch
from core.engine.channel_sync import ChannelSyncService
from core.adapters.link.apple_health.store import Store
from test_service import page,sample,uid,encode,TIME,START,END,MIB,Q,SLEEP
import unittest,base64,hashlib

class Extra(t.Service):
    def setUp(self):
        super().setUp()
        self.c=self.bind()
        self.st=self.rt.engine.links['apple_health'].channel_store()

    def test_D04(self):
        for extra in (0,1):
            s=uid()
            raw=encode(sample(metadata={'x':'雪'}))
            i=raw.index('雪'.encode())+1
            raw=raw.ljust(64*MIB+extra)
            digest=hashlib.sha256(raw).hexdigest()
            points=[0,i,i+30]+[(j-2)*64*MIB//30 for j in range(3,32)]+[len(raw)]
            for j in range(32):
                p=page(terminal=j==31)
                del p['records']
                p['record_part']=self.glue['part'](j,32,digest,base64.b64encode(raw[points[j]:points[j+1]]).decode())
                if j==1:
                    self.put(p,s,j,owner=self.b,status=403)
                    self.put(dict(p,record_part=dict(p['record_part'],data='!!')),s,j,status=422)
                self.put(p,s,j,status=202 if j<31 else 422 if extra else 200)
            self.assertEqual(len(self.rows()),1)

    def test_D01(self):
        with self.rt.repository.connect() as db:
            db.execute("UPDATE accounts SET status='inactive' WHERE account_id=?",(self.b,))
        self.assertEqual(len(self.http('GET','/accounts')['accounts']),2)
        with self.st.db(self.c,write=True) as (db,_):
            db.execute('UPDATE bindings SET active=0')
        self.put(page(sample()),status=403)
        self.assertFalse(self.evidence(self.c))

    def test_D02(self):
        def snapshot():
            with self.st.db(self.c) as (db,_):
                return [db.execute('select count(*) from '+x).fetchone()[0] for x in
                        'streams pages parts revisions heads page_revisions'.split()]
        before=snapshot()
        self.put(page(sample()),headers={'X-Body-MD5':'0'*32},status=400)
        self.assertEqual(before,snapshot())
        records=[]
        for k in 'workout_route heartbeat_series electrocardiogram audiogram clinical attachment correlation category sample'.split():
            r=sample(data=dict(parent_uuid=uid(),workout_uuid=uid(),value=987,members=[],points=[3,1,2]))
            records.append(r)
            self.put(page(r,kind=k,name='HKFuture'+k))
        self.assertEqual([x.payload for x in self.st.current(self.c,limit=20)],records)
        with self.rt.repository.connect() as db:
            self.assertEqual(db.execute('select count(*) from unified_records').fetchone()[0],0)

    def test_D03(self):
        self.put(page(sample(start_date=END,end_date=END)),status=422)
        for sel in [dict(TIME,start=END,end=START),dict(TIME,timezone='Bad/Zone')]:
            self.put(page(selection=sel),status=422)
        self.put(page(sample(end_date=END.replace('02T','03T'))))
        for sel in [dict(TIME,start=START.replace('01T','03T'),end=END.replace('02T','04T')),
                    dict(TIME,timezone='UTC'),dict(kind='anchor')]:
            self.put(page(selection=sel))
        self.assertEqual(len(self.st.coverage_entries(self.c)),4)
        self.assertEqual(len(self.rows()),1)

    def test_D05(self):
        with self.st.db(self.c,write=True) as (db,_):
            db.execute("create trigger stop before insert on pages begin select raise(abort,'test'); end")
        self.put(page(sample()),status=503)
        self.assertEqual(len(self.evidence(self.c)),1)
        self.assertFalse(self.st.current(self.c))
        with self.st.db(self.c,write=True) as (db,_):
            db.execute('drop trigger stop')
        for _ in range(2):
            self.ops.sync.recover(account_id=self.a)
            self.assertEqual(len(self.rows()),1)

    def test_D06(self):
        with self.rt.repository.connect() as db:
            db.execute("create trigger stop before insert on unified_records when (select count(*) from unified_records)=1 begin select raise(abort,'test'); end")
        p=page(sample(1),sample(2))
        d=self.put(p,status=202)
        self.assertEqual(d['page']['integration']['confirmed_revisions'],1)
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.st.pending_count(self.c),1)
        self.assertIsNone(self.st.coverage_entries(self.c)[0]['integrated_through'])
        with self.rt.repository.connect() as db:
            db.execute('drop trigger stop')
        with patch.object(Store,'acknowledge',side_effect=OSError):
            self.ops.sync.recover(account_id=self.a)
        self.assertEqual(len(self.rows()),2)
        for _ in range(2):
            self.ops.sync.recover(account_id=self.a)
            self.assertEqual(self.st.pending_count(self.c),0)
            self.assertEqual(len(self.rows()),2)

    def test_D07(self):
        with ChannelSyncService(self.rt.engine,self.ops.context).lease(self.c):
            self.put(page(sample()),status=409,code='LEASE_BUSY')
        self.assertFalse(self.evidence(self.c))
        self.put(page(sample()))
        self.keys.values.clear()
        self.put(page(sample()),status=503,code='KEY_UNAVAILABLE')

    def test_D08(self):
        self.put(page(sample(1,device={'name':'a'}),sample(2,device={'name':'b'})))
        self.assertEqual(sorted(x.payload.count for x in self.rows()),[1,2])
        for k in ['RestingHeartRate','WalkingHeartRateAverage']:
            self.quantity(k,70,'count/min')
        self.assertEqual(len({x.payload.behavior for x in self.rows('heart_rate_estimate')}),2)

    def test_D09(self):
        self.quantity('BodyMass',70,'kg')
        b=self.quantity('BodyMass',71,'kg')
        self.assertEqual(self.ops.health.profile(account_id=self.a)['fields']['weight_kg']['state'],'conflict')
        self.put(page(dict(operation='delete',uuid=b['uuid']),name=Q+'BodyMass'))
        self.assertEqual(self.ops.health.profile(account_id=self.a)['profile']['weight_kg'],70)

    def test_D10(self):
        def point(h):
            return f'2026-12-01T{int(h):02}:{int(h%1*60):02}:00+08:00'
        def send(a,b,v):
            self.put(page(sample(start_date=point(a),end_date=point(b),data={'value':v}),kind='category',name=SLEEP))
        for args in [(0,8,0),(.5,4.5,3),(4.5,4.75,2),(4.75,7.25,4),(1,2,3)]:
            send(*args)
        p=self.rows('sleep')[0].payload
        self.assertEqual((p.in_bed_seconds,p.observed_asleep_seconds,p.observed_awake_seconds,p.total_sleep_seconds),(28800,23400,900,None))
        send(1,2,2)
        self.assertEqual(self.rows('sleep')[0].payload.conflict_seconds,3600)

if __name__=='__main__':
    unittest.main()
