from tcp03 import Extra,sample,page,uid,encode,unittest,base64,hashlib,Store,patch
from core.language.models import HealthError

class Last(Extra):
    def test_last04(self):
        def part(raw,i):
            p=page(terminal=bool(i))
            del p['records']
            p['record_part']=self.glue['part'](i,2,hashlib.sha256(raw).hexdigest(),base64.b64encode(raw[i:i+1]).decode())
            return p
        s=uid()
        self.put(page(sample(),terminal=False),s)
        self.put(part(b'{}',0),s,1,status=202)
        self.put(part(b'[]',0),s,2,status=422)
        self.put(part(b'{}',1),s,2,status=422)
        self.http('POST',self.path(s,self.b)+'/abandon',status=403)
        self.http('POST',self.path(s)+'/abandon')
        self.ops.sync.recover(account_id=self.a)
        self.assertEqual(len(self.rows()),1)
        with self.st.db(self.c) as (db,_):
            self.assertEqual(db.execute('select count(*) from parts').fetchone()[0],0)

    def test_last06(self):
        r=sample()
        self.put(page(r))
        self.launch()
        b=self.bind(self.b,'b')
        s=uid()
        with patch.object(Store,'acknowledge',side_effect=OSError):
            self.put(page(r),s,owner=self.b,status=202)
        snap=lambda:(self.st.current(b),self.st.pending(b),self.st.coverage_entries(b),self.http('GET',self.path(s,self.b)),self.rows(owner=self.b))
        before=snap()
        with self.assertRaises(HealthError):
            self.ops.data.purge_connection(b.connection_id,account_id=self.a)
        with self.assertRaises(HealthError):
            self.ops.integration.related(account_id=self.a,channel_record_id=self.st.pending(b)[0].channel_record_id)
        self.ops.sync.recover(account_id=self.a)
        self.ops.data.purge_connection(self.c.connection_id,account_id=self.a)
        self.assertEqual(before,snap())
        self.ops.sync.recover(account_id=self.b)
        self.assertEqual(self.st.pending_count(b),0)

if __name__=='__main__':unittest.main()
