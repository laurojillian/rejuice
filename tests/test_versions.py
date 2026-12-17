"""Independent, synthetic multi-build checks. No installed .rejuice history required."""
import hashlib,threading,unittest,zipfile,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch
import engine,insights,vault,timeline

UID='A'*32
TRIAL='u:'+UID

def fixture(home):
    data=home/'Data'
    roots=[home/k for k in ('A','B','C')]
    for i,p in enumerate(roots):
        p.mkdir()
        (p/'trial.mtalent').write_text('Talent Demo < uid='+UID+' >\n{\nmyDamage '+str([2,4,2][i])+'\nmyTags\n{\nItemTag First Check_Tag\n}\n}\n')
        (p/'same.txt').write_bytes(b'same file')
        (p/('before.bin' if i!=1 else 'after.bin')).write_bytes(b'\0'*314)
        if i!=1:(p/'gap.mtalent').write_text('Talent Placeholder < uid='+'B'*32+' >\n{\nmyDamage 3\n}\n')
    names=['Y8S4 PTS','Y8S4 Live','Y8S4 Hotfix']
    runs=[]
    for i in [0,1]:
        r=engine.run(roots[i:i+2],names[i:i+2],'Game Files',data=data)
        runs.append(Path(r['directory']))
        insights.build(runs[-1])
    vault.sync(data)
    return data,roots,runs

class Versions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home=tempfile.TemporaryDirectory()
        cls.base,cls.roots,cls.originals=fixture(Path(cls.home.name))

    @classmethod
    def tearDownClass(cls):
        cls.home.cleanup()

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data=shutil.copytree(self.base,Path(temp.name)/'Data')
        self.p=self.data/self.originals[0].name
        self.stop=threading.Event()
        self.ctx=vault.connect(self.data)
        self.db=self.ctx.__enter__()
        self.addCleanup(self.ctx.__exit__,None,None,None)

    def series(self):
        return timeline.series(self.db,self.data,self.stop,lambda msg:None)

    def test_import_idempotent(self):
        self.assertEqual(vault.sync(self.data),0)
        self.assertEqual([x['uses'] for x in vault.snapshots(self.db)],[1,2,1])
        self.assertEqual([x['stage'] for x in vault.snapshots(self.db)],list(vault.TYPES[:3]))
        self.assertEqual(vault.stats(self.db)['pools'],2)
        self.assertGreater(vault.stats(self.db)['reused'],0)

    def test_reversion_and_gap(self):
        result=self.series()
        trial=next(r for r in result['rows'] if r[1]==TRIAL)
        self.assertEqual(trial[2][0],trial[2][-1])
        self.assertNotEqual(trial[2][0],trial[2][1])
        field=result['details'][trial[0]]['values'][0]
        self.assertEqual([field[4][result['entries'][i][3]][0] for i in trial[2]],['2','4','2'])
        gap=next(r for r in result['rows'] if r[1]=='u:'+'B'*32)
        self.assertEqual(gap[2][1],0)
        self.assertTrue(gap[4])
        self.assertTrue(any(x[2]=='before.bin' and x[3]=='after.bin' for x in result['moved']))

    def test_manage(self):
        vault.move(self.db,3,-1)
        vault.edit(self.db,1,'Renamed','Other','Test',True)
        self.assertEqual([v['id'] for v in vault.snapshots(self.db)],[3,2])
        self.assertEqual([x[:2] for x in self.series()['moved']],[[2,3]])
        self.assertEqual(vault.snapshots(self.db,True)[0]['label'],'Renamed')
        self.assertEqual(vault.sync(self.data),0)

    def test_review_signals(self):
        self.assertIn('Y9S1',timeline.review_label('Item','New_Y9S1_Crystal','',[(8,4)]))
        self.assertFalse(timeline.review_label('Item','New_Y8S3_Crystal','',[(8,4)]))
        self.assertFalse(timeline.review_label('Item','New_Y9S1_Crystal','',[]))
        self.assertEqual(timeline.review_label('WIP','demo','',[]),'WIP')

    def test_exact_file_retained_through_pack(self):
        timeline.rule(self.db,'Exact file','BEFORE.bin')
        with self.assertRaises(ValueError):timeline.rule(self.db,'Exact file','../bad')
        with self.db:
            r=self.series()
            self.assertEqual(r['alerts'],1)
            self.assertEqual(r['files'][0][1][1],['',0])
        for path in self.originals:vault.pack(self.data,path.name,self.stop)
        self.assertEqual(self.series()['files'],r['files'])
        timeline.rule(self.db,'Exact file','after.bin')
        self.assertEqual(self.series()['files'][0][1],[None,None,None])

    def test_watch(self):
        for kind,pattern in [('Name','demo'),('UID','AAAA'),('Path','trial.'),('Tag','check_tag'),('Category','Talent')]:
            with self.db:self.db.execute('delete from rules')
            timeline.rule(self.db,kind,pattern)
            report=self.series()
            self.assertTrue(next(r[3] for r in report['rows'] if r[1]==TRIAL),kind)
            self.assertGreaterEqual(report['alerts'],1)

    def test_original_copies(self):
        for i in [1,2]:
            vault.retain(self.db,self.data,i,self.roots[i-1]/'same.txt',self.stop)
        self.assertEqual(self.db.execute('select count(*) from originals').fetchone()[0],1)
        vault.forget(self.db,1,'same.txt')
        vault.recover(self.db,2,'same.txt',self.data/'restored')
        self.assertEqual((self.data/'restored').read_bytes(),b'same file')
        with self.assertRaises(FileExistsError):vault.recover(self.db,2,'same.txt',self.data/'restored')
        vault.forget(self.db,2,'same.txt')
        self.assertEqual(vault.stats(self.db)['kept'],0)

    def test_source_mismatch(self):
        with self.assertRaises(ValueError):vault.retain(self.db,self.data,1,self.roots[1]/'same.txt',self.stop)
        f=self.roots[0]/'same.txt'
        with patch.object(hashlib,'sha256',return_value=hashlib.sha256(b'other')):
            with self.assertRaises(ValueError):vault.retain(self.db,self.data,1,f,self.stop)

    def test_pack_restore(self):
        checks=[vault.checksum(self.p/f,self.stop) for f in vault.INDEXES]
        archive=vault.pack(self.data,self.p.name,self.stop)
        self.assertTrue(archive.exists())
        self.assertFalse((self.p/vault.INDEXES[0]).exists())
        self.assertTrue(timeline.write(self.data)[0].exists())
        vault.restore(self.data,self.p.name,self.stop)
        self.assertFalse(archive.exists())
        self.assertEqual(checks,[vault.checksum(self.p/f,self.stop) for f in vault.INDEXES])
        self.assertTrue(insights.ready(self.p))

    def test_interrupted_pack(self):
        self.stop.set()
        with self.assertRaises(engine.Cancelled):vault.pack(self.data,self.p.name,self.stop)
        self.assertFalse((self.p/vault.PACK).exists())
        self.assertTrue(insights.ready(self.p))

    def test_bad_archive_retained(self):
        archive=vault.pack(self.data,self.p.name,self.stop)
        with zipfile.ZipFile(archive,'a') as z:z.writestr('../outside','no')
        with self.assertRaises(ValueError):vault.restore(self.data,self.p.name,self.stop)
        self.assertTrue(archive.exists())
        self.assertFalse((self.data/'outside').exists())

    def test_conflict(self):
        archive=vault.pack(self.data,self.p.name,self.stop)
        path=self.p/vault.INDEXES[0]
        path.write_bytes(b'different')
        with self.assertRaises(ValueError):vault.restore(self.data,self.p.name,self.stop)
        self.assertEqual(path.read_bytes(),b'different')
        self.assertTrue(archive.exists())

    def test_rollback(self):
        other=self.data/'fresh'
        other.mkdir()
        shutil.copytree(self.p,other/self.p.name)
        with vault.connect(other) as db:
            def cancel(msg):
                if 'Storing' in msg:self.stop.set()
            with self.assertRaises(engine.Cancelled):vault.register(db,other,self.p.name,self.stop,cancel)
            self.assertEqual(vault.snapshots(db),[])
            self.assertEqual(vault.stats(db)['texts'],0)

    def test_hidden_and_canceled_report(self):
        p,_=timeline.write(self.data)
        old=p.read_bytes()
        for v in vault.snapshots(self.db):vault.edit(self.db,v['id'],'x','Other','',True)
        with self.assertRaises(ValueError):timeline.write(self.data)
        self.assertEqual(old,p.read_bytes())
        self.stop.set()
        with self.assertRaises(engine.Cancelled):vault.sync(self.data,self.stop)
        self.assertNotIn(b'__HISTORY__',old)

if __name__=='__main__':unittest.main()
