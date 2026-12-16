from tcp03 import Extra,sample,page,uid,START,END,ChannelSyncService,patch,unittest
from pathlib import Path
from core.bootstrap import bootstrap
import json

class Gates(Extra):
    def test_end02(self):
        records=[]
        for line in Path('docs/apple-health-api/README.md').read_text().splitlines():
            if line.startswith('| workout_route HK'): active=True
            elif not records or not line.startswith('| '): continue
            k,n=line.split('|')[1].split()
            r=sample(data=json.loads(line.split(chr(96))[1]))
            records.append(r)
            self.put(page(r,kind=k,name=n))
            if k=='sample':break
        self.assertEqual(len(records),9)
        self.assertEqual([x.payload for x in self.st.current(self.c,limit=20)],records)
        self.assertFalse(self.rows('all'))

    def test_end03(self):
        s=uid()
        sel=dict(page()['selection'],read_visibility={'earliest':START})
        self.put(page(terminal=False,selection=sel),s)
        self.assertFalse(self.st.coverage_entries(self.c))
        self.put(page(selection=sel),s,1)
        with self.st.db(self.c) as (db,cipher):
            self.assertEqual(json.loads(cipher.decrypt(db.execute('select scope from streams').fetchone()[0]))[1],sel)
        self.launch()
        b=self.bind(self.b,'b')
        self.assertFalse(self.st.coverage_entries(b))
        self.put(page(),owner=self.b)
        self.assertEqual(len(self.st.coverage_entries(self.c)),1)

    def test_end07(self):
        args=dict(account_id=self.a,connection_id=self.c.connection_id)
        print('push',self.ops.sync.run(**args,start=START,end=END).get('status'))
        self.put(page(sample()))
        with ChannelSyncService(self.rt.engine,self.ops.context).lease(self.c):
            for result in [self.ops.sync.recover(account_id=self.a),self.ops.integration.reintegrate(**args)]:
                print('busy',result['status'],[x['code'] for x in result['errors']])
        old=self.keys.values.copy()
        self.keys.values.clear()
        ops=bootstrap(self.root,key_store=self.keys).operations(self.actor)
        result=ops.sync.recover(account_id=self.a)
        print('lost',result['status'],[x['code'] for x in result['errors']])
        self.assertFalse(self.keys.values)
        self.keys.values.update(old)
        original=ChannelSyncService.guard
        def purge(sync,c):
            self.ops.data.purge_connection(**args)
            return original(sync,c)
        with patch.object(ChannelSyncService,'guard',purge):
            self.put(page(sample()),status=403)
        self.assertFalse(self.rows())
        self.assertFalse(self.evidence(self.c))

    def test_end09(self):
        def q(v,u='kcal'):return dict(value=v,unit=u)
        for z,offset,v in [('UTC','Z',80),('UTC','Z',90),('Asia/Shanghai','+08:00',120)]:
            r=dict(operation='upsert',report_day='2026-01-01',timezone=z,start_date='2026-01-01T00:00:00'+offset,end_date='2026-01-02T00:00:00'+offset,
              data=dict(move_mode='energy',move_energy=q(v),move_energy_goal=q(300),stand=q(2,'count'),stand_goal=q(12,'count')))
            self.put(page(r,kind='activity_summary',name='HKActivitySummary',selection=dict(kind='report_day',timezone=z,start='2026-01-01',end='2026-01-02')))
        self.assertEqual(sorted((x.payload.move_energy_kcal,x.payload.move_energy_goal_kcal,x.payload.stand_goal_hours) for x in self.rows('activity_ring_summary')),[(90,300,12),(120,300,12)])

if __name__=='__main__':unittest.main()
