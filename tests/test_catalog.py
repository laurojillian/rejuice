"""Independent, synthetic Windows directory trees. No live export necessary."""
import tempfile,unittest,threading,hashlib,sqlite3,json,os
from pathlib import Path
import catalog,engine
from lookup import *
from threading import Event

class FullScan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(dir=engine.APP)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.home=Path(cls.tmp.name)
        cls.paths=[cls.home/'Ä A',cls.home/'二 B']
        cls.data=cls.home/'test'
        for i,p in enumerate(cls.paths):
            d=p/'nested'/'分支'
            d.mkdir(parents=True)
            (d/'same.dat').write_bytes(b'\0some raw bytes\x01')
            (d/'config.juice').write_text('UID=ABCD9900\npath "hunter/folder/test.juice"\n' + ('alpha old' if not i else 'beta new')+'\nこんにちは\nCAFÉ',encoding='utf-8')
            (d/'short').write_bytes(b'q')
            (d/'short2').write_bytes(b'ok')
            (d/'empty').touch()
            (d/'test.pem').write_text('skipme')
            (d/'test.txt').write_text('\ufeffText with <script>alert(1)</script>',encoding='utf-8')
            (d/'win.txt').write_text('This is UTF16',encoding='utf-16')
            (p/('left' if i==0 else 'right')).write_bytes(b'test')
            for n in range(125):(p/f'repeat_{n}.txt').write_text('Repeated Word')
        (cls.paths[1]/'nested'/'different.xyz').write_bytes(b'xyz')
        cls.result=engine.run(cls.paths,['A<script>','B'],catalog.PROFILE,data=cls.data)
        cls.idx=cls.result['directory']/'Index.sqlite3'

    def search(self,*a,**kw):
        q=Query(*a,**kw)
        with connection(self.idx,Event()) as db:
            count=lookup(db,q,Event())
            return count,page(db,0)

    def test_private_dotenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folders=[root/'Alpha',root/'Beta']
            for folder in folders:
                folder.mkdir()
                for name in ['.env','.ENV.local','backup.pem']:
                    (folder/name).write_text('private-synthetic-value')
            for reuse in [False, True]:
                result=engine.run(folders,['A','B'],catalog.PROFILE,data=root/'Data',incremental=reuse)
                with connection(result['directory']/'Index.sqlite3',Event()) as db:
                    for side in ['a','b']:
                        self.assertEqual(db.execute(f"select count(*) from {side} where kind='P' and doc is null").fetchone()[0],3)

    def test_counts(self):
        self.assertEqual(self.result['stats']['counts'],[132,1,1,2,0])
        self.assertEqual(self.result['sizes'],[134,135])
        self.assertLess(self.result['stats']['docs'],20)

    def test_pages(self):
        with connection(self.idx,Event()) as db:
            self.assertEqual(lookup(db,Query('Repeated','Full text'),Event()),125)
            l=page(db,0)+page(db,1)
            self.assertEqual(len(set(r['path'] for r in l)),125)
            self.assertEqual(len(page(db,2)),0)
            self.assertTrue(all(r['mask']==3 for r in l))

    def test_paths(self):
        self.assertEqual(self.search('*.juice')[0],1)
        self.assertEqual(self.search('分支',state='Changed')[0],1)
        self.assertEqual(self.search(path='nested/',suffix='txt')[0],2)
        self.assertEqual(self.search(scope=SCOPES[2],state='A only')[0],0)
        self.assertEqual(self.search(state='Differences')[0],4)
        self.assertEqual(self.search(state='B only')[0],2)
        self.assertEqual(self.search('q','Substring',path='nested/',suffix='(none)')[0],1)

    def test_terms(self):
        self.assertEqual(self.search('alpha','Full text')[1][0]['mask'],1)
        self.assertEqual(self.search('alpha','Full text',scope=SCOPES[2])[0],0)
        self.assertEqual(self.search('café beta','Full text')[0],1)
        self.assertEqual(self.search('bcD99','Substring')[1][0]['mask'],3)
        self.assertEqual(self.search('ABCD9900','Reference')[1][0]['mask'],3)
        self.assertEqual(self.search('hunter/folder/test.juice','Reference')[0],1)
        self.assertEqual(self.search('hunter/missing/test.juice','Reference')[0],0)
        self.assertEqual(self.search('こんにちは','Full text')[0],1)
        self.assertEqual(self.search('UTF16','Full text')[0],1)
        self.assertEqual(self.search('skipme','Substring')[0],0)
        self.assertEqual(self.search('ok','Full text')[0],1)
        self.assertEqual(self.search('q','Full text')[0],1)

    def test_hashes(self):
        for f in self.paths[0].rglob('*'):
            if not f.is_file():continue
            if 'repeat' in f.name:continue
            sha=hashlib.sha256(f.read_bytes()).hexdigest()
            n,l=self.search(sha,'SHA-256')
            self.assertEqual(n,2 if f.name=='left' else 1)
            self.assertTrue(any(r['ha']==sha and r['path']==f.relative_to(self.paths[0]).as_posix() for r in l))
        self.assertEqual(self.search(hashlib.sha256(b'xyz').hexdigest()[:14],'SHA-256')[1][0]['mask'],2)

    def test_export(self):
        with connection(self.idx,Event()) as db:
            q=Query('repeated','Full text')
            lookup(db,q,Event())
            path=export(db,self.idx.parent,q,Event())
            saved=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(saved['files']),125)
            self.assertEqual(saved['files'][0]['matches'],'A+B')
            self.assertEqual(saved['files'][0]['state'],'Unchanged')
            self.assertEqual(saved['filter']['mode'],'Full text')
            self.assertTrue(path.name.startswith('Selection-'))
            text=(self.idx.parent/'Rejuice.html').read_text('utf8')
            self.assertIn('lang="en"',text)
            self.assertIn('Export coverage',text)
            self.assertIn('File status',(self.idx.parent/'Findings.md').read_text('utf8'))

            self.assertNotIn('A<script>',(self.idx.parent/'Rejuice.html').read_text(encoding='utf-8'))

    def test_cancel(self):
        prior=engine.history(self.data)
        for limit in [0,35,70,78,98]:
            stop=Event()
            with self.assertRaises(engine.Cancelled):
                engine.run(self.paths,['A','B'],catalog.PROFILE,data=self.data,stop=stop,
                    progress=lambda pct,msg:stop.set() if pct>=limit else None)
            self.assertEqual(engine.history(self.data),prior)
        self.assertFalse(list(self.data.glob('.full-*')))

    def test_reverse(self):
        r=engine.run(self.paths[::-1],['B','A'],catalog.PROFILE,data=self.data)
        self.assertEqual(r['stats']['counts'],[132,1,2,1,0])

    def test_unchanged(self):
        r=engine.run([self.paths[0]]*2,['A','A'],catalog.PROFILE,data=self.data)
        self.assertEqual(r['stats']['counts'],[134,0,0,0,0])

    def test_season_folder(self):
        for p in (self.home/'Season A',self.home/'Season B'):
            for branch in ('raw_files','images','sounds','materials','models','outputs'):
                d=p/branch
                d.mkdir(parents=True)
                (d/'example.file').write_text('Test')
        result=engine.run([self.home/'Season A',self.home/'Season B'],['A','B'],catalog.PROFILE,data=self.data)
        self.assertEqual(result['sizes'],[5,5])
        with connection(result['directory']/'Index.sqlite3',Event()) as db:
            self.assertEqual(lookup(db,Query('outputs'),Event()),0)
        with self.assertRaises(ValueError):
            engine.run([self.home/'Season A',self.paths[1]],['A','B'],catalog.PROFILE,data=self.data)

    def test_large_text(self):
        from viewer import Evidence
        src=self.home/'Long'
        src.mkdir()
        target=src/'huge.decompiled'
        with target.open('wb') as f:
            f.write(b'firstword\n')
            for n in range(34):
                f.write((b'x'*510+b'\r\n')*2048)
            f.write(b'LastToken777\n')
        r=engine.run([src,src],['A','B'],catalog.PROFILE,data=self.data)
        self.assertEqual(r['stats']['large'],[1,1])
        for q in (Query('LastToken777','Reference'),Query('sttoken77','Substring'),Query('firstword LastToken777','Full text')):
            with connection(r['directory']/'Index.sqlite3',Event()) as db:
                self.assertEqual(lookup(db,q,Event()),1)
                row=page(db,0)[0]
                view=Evidence(db,row,q,Event())
                self.assertTrue(view.matches and view.parts>1)
                self.assertIn('LastToken777',Evidence(db,row,q,Event(),(view.parts-1,view.hits)).texts[0][-1])

    def test_bad_path(self):
        for root in ('',r'\\server\x','bad',self.home/'missing'):
            with self.assertRaises((ValueError,OSError)):catalog.root_path(root)
        with self.assertRaises(ValueError):
            engine.run([self.data,self.data],['X','Y'],catalog.PROFILE,data=self.data)
        with self.assertRaises(ValueError):self.search('not hash','SHA-256')
        with self.assertRaises(ValueError):self.search('','Full text')

if __name__=='__main__':unittest.main(verbosity=2)
