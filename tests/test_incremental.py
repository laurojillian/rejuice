"""Independent Windows integration tests for cache selection and equivalence."""
from pathlib import Path
from contextlib import closing
from threading import Event
import tempfile,unittest,sqlite3,os
import engine,lookup,incremental


class Incremental(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.data=home/'Data'
        self.roots=[home/k/'raw_files' for k in ('Old Å','New 二')]
        for i,p in enumerate(self.roots):
            p.mkdir(parents=True)
            for name in ['a/a','a-x','a1','a.v','Ä folder/🧭.txt','二','b/xy','b/c/d','b/d','z']:
                (p/name).parent.mkdir(parents=True,exist_ok=True)
                (p/name).write_text('baseline '+str(i)+name,encoding='utf8')
            (p/'hidden.pem').write_text('HIDEme')
            (p/'xx.raw').write_bytes(b'\0\0abcd')
        self.original=self.scan()
        self.assertEqual(self.hits(self.original),[0,0])

    def scan(self,roots=None,**kwargs):
        return engine.run(roots or self.roots,['A','B'],'Game Files',data=self.data,**kwargs)

    def hits(self,run):return [r['files'] for r in run['stats']['reuse']]

    def count(self,r,word):
        with lookup.connection(r['directory']/'Index.sqlite3',Event()) as db:
            return lookup.lookup(db,lookup.Query(word,'Full text'),Event())

    def contents(self,r):
        with lookup.connection(r['directory']/'Index.sqlite3',Event()) as db:
            return [list(map(tuple,db.execute(f'select path,size,kind,sha,error from {s} order by path'))) for s in 'ab']

    def test_reverse_and_independent(self):
        r=self.scan(self.roots[::-1])
        self.assertEqual(self.hits(r),[12,12])
        self.assertEqual([x['side'] for x in r['stats']['reuse']],['b','a'])
        self.assertEqual(self.contents(r),self.contents(self.original)[::-1])
        self.assertEqual(self.count(r,'baseline'),10)
        self.assertEqual(self.count(r,'HIDEme'),0)

    def test_add_remove_edit_rename(self):
        a,b=self.roots
        (a/'a-x').unlink()
        (a/'a1').write_text('changedTokenHere')
        (a/'z').rename(a/'notz')
        (b/'new').write_text('brandnew')
        warm=self.scan()
        cold=self.scan(incremental=False)
        self.assertEqual(self.hits(warm),[9,12])
        self.assertEqual(self.hits(cold),[0,0])
        self.assertEqual(self.contents(warm),self.contents(cold))
        self.assertEqual(warm['stats']['counts'],cold['stats']['counts'])
        for term in ('brandnew','changedTokenHere'):
            self.assertEqual(self.count(warm,term),1)

    def test_preserved_time_requires_full(self):
        f=self.roots[1]/'xx.raw'
        stat=f.stat()
        f.write_bytes(b'\0\0dcba')
        os.utime(f,ns=(stat.st_atime_ns,stat.st_mtime_ns))
        strict=self.scan(incremental=False)
        self.assertEqual(strict['stats']['counts'][1],11)
        self.assertEqual(self.hits(strict),[0,0])

    def test_season_branch_both_directions(self):
        for p in self.roots:
            for d in ('images','outputs'):
                (p.parent/d).mkdir()
                (p.parent/d/'a1').write_text('newImage' if d=='images' else 'skipOutput')
        full=self.scan([p.parent for p in self.roots])
        self.assertEqual(self.hits(full),[12,12])
        self.assertEqual(self.count(full,'newImage'),1)
        self.assertEqual(self.count(full,'skipOutput'),0)
        self.assertEqual(self.hits(self.scan([p.parent for p in self.roots])),[13,13])
        self.assertEqual(self.hits(self.scan()),[12,12])

    def test_canceled_keeps_history(self):
        stop=Event()
        def cancel(n,t):
            if 'previous snapshot' in t:stop.set()
        with self.assertRaises(engine.Cancelled):self.scan(stop=stop,progress=cancel)
        self.assertEqual(len(engine.history(self.data)),1)
        self.assertFalse(list(self.data.glob('.full-*')))

    def test_missing_index_falls_back(self):
        (self.original['directory']/'Index.sqlite3').rename(self.original['directory']/'missing')
        self.assertEqual(self.hits(self.scan()),[0,0])

    def test_previous_error_retried(self):
        with closing(sqlite3.connect(self.original['directory']/'Index.sqlite3')) as db,db:
            db.execute("update a set kind='!',error='Read error',sha=NULL,doc=NULL where path='a1'")
        self.assertEqual(self.hits(self.scan()),[11,12])

if __name__=='__main__':unittest.main()
