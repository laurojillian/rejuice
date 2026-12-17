"""Portable patch analysis fixtures."""
import unittest,tempfile,threading,json
from pathlib import Path
import patchintel as pi
import engine,insights


def field(kind,a,b,mode='Base',changed=True):
    return dict(kind=kind,mode=mode,label=kind,a={'display':str(a)} if a is not None else None,
                b={'display':str(b)} if b is not None else None,changed=changed)


class Patch(unittest.TestCase):
    def test_stack_cap(self):
        rows=[field('rate',13,85),field('cap',30,20),field('cap',10,10,'PvP')]
        result,=pi.model(rows)
        self.assertIn('390%',result['a'])
        self.assertIn('1700%',result['b'])
        self.assertEqual(result['mode'],'Base')

    def test_ambiguous_stacks(self):
        rows=[field('rate',13,85),field('rate',14,86),field('cap',30,20)]
        self.assertEqual(pi.model(rows),[])
        self.assertEqual(pi.model([field('rate',13,None),field('cap',30,20)]),[])

    def test_backpack(self):
        result,=pi.model([field('transferBase',60,65),field('transferBonus',52,57),field('transferTotal',112,122)])
        self.assertEqual(result['b'],'65% + 57 pp = 122%')
        result,=pi.model([field('transferBase',35,35),field('transferBonus',25,25),field('transferTotal',70,70)])
        self.assertNotIn('+',result['b'])

    def test_directions(self):
        self.assertEqual(pi.direction(field('hits',100,50),'Talent'),'Buff')
        self.assertEqual(pi.direction(field('cap',30,20),'Talent'),'Nerf')
        self.assertEqual(pi.direction(field('unknown',1,5),'Talent'),'')
        self.assertEqual(pi.direction(field('rate',5,9),'Configuration'),'')
        self.assertEqual(pi.direction(field('rate',None,10),'Talent'),'')

    def test_mixed(self):
        vals=[dict(field('rate',13,85),direction='Buff'),dict(field('cap',30,20),direction='Nerf')]
        self.assertEqual(pi.classify(dict(category='Talent'),'Numeric changes',vals,[],None),('High','Mixed'))

    def test_automatic_offline_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            roots=[home/n for n in 'ab']
            for i,r in enumerate(roots):
                r.mkdir()
                (r/'sample.mtalent').write_text(f'Talent Example <uid={1:032X}>\n{{\nmyDamage {2+i}\n}}')
            (roots[1]/'new.mitem').write_text(f'ArmorItem New <uid={2:032X}>\n{{\nmyIsNamed TRUE\n}}')
            path=engine.run(roots,['</script><img src=x>','Later'],'Game Files',data=home/'data')['directory']
            insights.build(path)
            report=path/pi.FILE
            page=report.read_text('utf8')
            self.assertNotIn('</script><img',page)
            data=json.loads(page.split('const report=')[1].split('\n')[0])
            self.assertEqual(len(data['entries']),2)
            self.assertTrue(any(e['kind']=='New' for e in data['entries']))
            event=threading.Event()
            event.set()
            with self.assertRaises(engine.Cancelled):
                pi.write(path,event)
            self.assertEqual(page,report.read_text('utf8'))

if __name__=='__main__':unittest.main()
