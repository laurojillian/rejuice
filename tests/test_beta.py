"""Offline 0.9 regression checks. All sources are synthetic."""
from pathlib import Path
import unittest,os,sys,sqlite3,json,time,zipfile,tempfile,threading,subprocess
from contextlib import closing
from unittest.mock import patch
import engine,library,performance,insights,lookup,catalog
from performance import Control

class Beta(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.data=self.home/'Data'
        self.roots=[self.home/v/'raw_files' for v in ['Old Å','New build']]
        for i,p in enumerate(self.roots):
            p.mkdir(parents=True)
            (p/'sample.mtalent').write_text('Talent Demo <uid='+'A'*32+'>\n{\nmyDamage '+str(1+i)+'\n}')
            (p/'same.txt').write_text('Test Text')
            (p/'binary').write_bytes(b'\0'*800)
    def scan(self,stop=None,progress=lambda *a:None):
        return engine.run(self.roots,['A','B'],'Game Files',stop or Control(),progress,self.data)
    def cancel(self,phase):
        stop=Control()
        with self.assertRaises(engine.Cancelled):
            self.scan(stop,lambda n,s:stop.set() if phase in s else None)
        self.assertFalse(engine.history(self.data))
        self.assertEqual(next(performance.jobs(self.data))['id'],stop.job)
        return stop.job
    def test_resume_phases(self):
        for phase in ('B · Scanning','Path index · 2/6','Building full-text','Full text ·','Checking file totals'):
            with self.subTest(phase):
                self.data=self.home/('Data'+str(len(list(self.home.glob('Data*')))))
                job=self.cancel(phase)
                r=self.scan(Control(resume=job))
                self.assertEqual(r['stats']['counts'],[2,1,0,0,0])
                with lookup.connection(r['directory']/'Index.sqlite3',Control()) as db:
                    self.assertEqual(lookup.lookup(db,lookup.Query('Demo','Full text'),Control()),1)
                self.assertFalse(list(performance.jobs(self.data)))
    def test_stale(self):
        job=self.cancel('Matching file paths')
        (self.roots[1]/'same.txt').write_text('New text')
        with self.assertRaisesRegex(ValueError,'changed'):self.scan(Control(resume=job))
        performance.discard(self.data,job)
        self.assertFalse(list(performance.jobs(self.data)))
        self.assertTrue(self.roots[1].is_dir())
        with self.assertRaises(ValueError):performance.discard(self.data,'../')
    def test_abrupt_exit(self):
        code="""import os,sys,engine,performance
from pathlib import Path
a,b,data=map(Path,sys.argv[1:])
engine.run([a,b],['A','B'],'Game Files',performance.Control(),lambda n,s:os._exit(37) if 'B · Scanning' in s else None,data)"""
        self.assertEqual(subprocess.run([sys.executable,'-B','-c',code,*self.roots,self.data],timeout=30).returncode,37)
        key=next(performance.jobs(self.data))['id']
        seen=[]
        self.assertEqual(self.scan(Control(resume=key),lambda n,s:seen.append(s))['stats']['counts'][1],1)
        self.assertTrue(any('Restored completed' in s for s in seen))
    def test_partial_reader(self):
        # Simulate the last committed batch of an interrupted side.
        job=self.cancel('A · Scanning')
        dbpath=self.data/('.scan-'+job)/'Report'/'Index.sqlite3'
        with closing(catalog.open_db(dbpath)) as db:
            catalog.ingest(db,'a',self.roots[0],Control(),lambda *a:None)
            db.execute("delete from meta")
            db.execute("delete from a where path='binary'")
            db.commit()
        r=self.scan(Control(resume=job))
        self.assertEqual(r['stats']['reuse'][0]['files'],2)
        self.assertEqual(r['stats']['counts'],[2,1,0,0,0])
    def test_definition_checkpoint(self):
        folder=self.scan()['directory']
        stop=Control()
        with self.assertRaises(engine.Cancelled):insights.build(folder,stop,lambda n,s:stop.set() if n>=64 else None)
        self.assertTrue((folder/'.definitions.sqlite3').exists())
        with patch('definition_cache.describe',side_effect=AssertionError('Reparsed')):
            insights.build(folder)
        self.assertTrue(insights.ready(folder))
        self.assertFalse((folder/'.definitions.sqlite3').exists())
    def test_pause_resume_and_stop(self):
        for cancel in [False,True]:
            stop=Control(16,512)
            self.assertLessEqual(stop.workers,4)
            stop.pause(True)
            result=[]
            worker=threading.Thread(target=lambda:result.append(stop.is_set()))
            worker.start();time.sleep(.03)
            self.assertFalse(result)
            if cancel:stop.set()
            else:stop.pause(False)
            worker.join(1)
            self.assertEqual(result,[cancel])
            self.assertFalse(worker.is_alive())
    def test_reader_gate(self):
        stop=Control(1,512)
        with performance.reader(self.roots[0],stop,'--inventory') as proc:
            out,_=proc.communicate(timeout=10)
            self.assertEqual(out.split()[0],b'3')
    def test_paused_reader(self):
        stop=Control(1,512)
        with performance.reader(self.roots[0],stop,'--inventory') as proc:
            stop.pause(True)
            try:
                time.sleep(.25)
                self.assertIsNone(proc.poll())
            finally:stop.pause(False)
            self.assertEqual(proc.communicate(timeout=10)[0].split()[0],b'3')
    def test_progress(self):
        for reuse in [False,True]:
            values=[performance.weighted(i,reuse) for i in range(101)]
            self.assertEqual(values,sorted(values))
            self.assertEqual([values[0],values[-1]],[0,100])
    def test_estimate(self):
        info=performance.forecast(performance.inventory(self.roots,Control(),lambda *a:None),self.data)
        self.assertEqual(info['files'],6)
        self.assertGreater(info['peak'],info['index'])
        self.assertIn('free',performance.summary(info))
        c=Control();c.started-=5
        self.assertIn('ETA',c.eta(50))
    def test_detection(self):
        self.assertEqual(set(library.detect(self.home)),set(self.roots))
        (self.roots[0]/'hunter').mkdir()
        self.assertEqual(library.detect(self.roots[0]/'hunter'),[self.roots[0]])
    def test_migration(self):
        run=self.scan()
        with closing(sqlite3.connect(self.data/'echo.sqlite3')) as db:
            db.executescript('drop table preferences;pragma user_version=0;')
        library.save(self.data,'search','A',dict(text='query'))
        self.assertEqual(engine.history(self.data)[0]['id'],run['id'])
        self.assertEqual(library.options(self.data,'search')['A']['text'],'query')
        library.save(self.data,'search','A',None)
        self.assertFalse(library.options(self.data,'search'))
        with closing(sqlite3.connect(self.data/'echo.sqlite3')) as db:db.execute('pragma user_version=12')
        with self.assertRaises(ValueError):engine.history(self.data)
    def test_backup(self):
        r=self.scan()
        library.save(self.data,'star',r['id'],True)
        path=library.backup(self.data,self.home/'save.zip',Control(),lambda *a:None)
        new=library.restore(path,self.home,Control(),lambda *a:None)
        self.assertTrue(library.options(new,'star')[r['id']])
        self.assertNotEqual(new,self.data)
        self.assertEqual(engine.history(new),engine.history(self.data))
        with patch.object(library,'PREF',self.home/'library.json'):
            self.assertEqual(library.activate(new),library.active())
        with self.assertRaises(ValueError):library.backup(self.data,path,Control(),lambda *a:None)
    def test_tampering(self):
        for entry in ['../bad','echo.sqlite3','x.exe','20000101-000000-00000001/../evil.html']:
            path=self.home/'bad.zip'
            with zipfile.ZipFile(path,'w') as z:
                z.writestr(library.MANIFEST,json.dumps(dict(format=1,sha256={'echo.sqlite3':'bad',entry:'bad'})))
                z.writestr('echo.sqlite3','bad')
                if entry!='echo.sqlite3':z.writestr(entry,'payload')
            with self.assertRaises(ValueError):library.restore(path,self.home,Control(),lambda *a:None)
        self.assertFalse(list(self.home.glob('Rejuice-Restored-*')))
    def test_diagnostics(self):
        self.scan()
        info=json.dumps(library.diagnostics(self.data))
        self.assertNotIn('Old',info)
        self.assertNotIn('raw_files',info)
        self.assertNotIn(self.home.name,info)

if __name__=='__main__':unittest.main()
