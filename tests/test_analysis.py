"""Independent semantic and integration tests. Only synthetic directories and databases."""
import unittest,tempfile,hashlib,json
from contextlib import closing
from threading import Event
from pathlib import Path
from PIL import Image
import definitions as d,insights,monitor,engine,previews,lookup

def source(n,lines,typ='Talent'):
    return f'{typ} Example{n} <uid = {n:032X}>\n{{\n'+lines+'\n}\n'

class Fields(unittest.TestCase):
    def test_categories(self):
        for suffix,typ,body,expected in [
            ('mgearset','GearSet','','Gear Set'),('mtalent','Talent','','Talent'),
            ('mitem','Item','myIsNamed TRUE','Named Item'),
            ('mitem','Item','myQuality Exotic','Exotic'),
            ('mitem','Item','myQuality Exotic\n\tItemTag Foo Vanity','Cosmetic'),
            ('mitem','PrototypeLayout','','Schematic'),('mitem','Blueprint','','Blueprint')]:
            with self.subTest(expected):
                self.assertEqual(d.describe('test.'+suffix,source(1,body,typ))[0]['category'],expected)

    def test_decimal(self):
        left=source(1,'myPercentageDamage 0.13\nmyCooldownPvP 0.020\nmySpriteId 20\nmyIndex 8')
        right=source(1,'myPercentageDamage 0.85\nmyCooldownPvP 0.001\nmySpriteId 40\nmyIndex 7')
        changes,unsafe=d.compare_values(left,right)
        self.assertFalse(unsafe)
        self.assertEqual([(v['channel'],v['delta'],v['b']['line']) for v in changes],
                         [('Base','+72 PP',3),('PvP','-0.019',4)])

    def test_permutation(self):
        block=lambda n:f'Attribute Foo{n}\n{{\nmyAttributeUID {n:032X}\nmyValue {n}\n}}\n'
        self.assertEqual(d.compare_values(source(1,block(2)+block(1)),source(1,block(1)+block(2))),([],[]))

    def test_unsafe(self):
        for s in ['myValue 1\nmyValue 2','myValue 1e999999999999999999999999','{\nmyValue 1','{\n'*500]:
            with self.subTest(s[:20]):
                c,w=d.compare_values(source(1,s),source(1,'myValue 3'))
                self.assertTrue(w)
                self.assertEqual(c,[])

    def test_archives(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            (folder/'hunter'/'sdf').mkdir(parents=True)
            out=folder/'data'
            self.assertRaisesRegex(ValueError,'extracted raw_files',engine.run,[folder,folder/'hunter'],['A','B'],'Game Files',data=out)
            self.assertFalse(out.exists())

    def test_recipe(self):
        data=source(10,f'myCraftedItem < uid={22:032X} > = name {33:032X}\nCraftingConditionItem "Has the item"\nmyBlueprintSubCategory Upgrade','CraftingBlueprintItem')
        fields=d.details(data)
        self.assertEqual(fields[0][-1],f'{33:032X}')
        self.assertEqual(fields[1][:3],('Condition','CraftingConditionItem · Has the item',4))
        self.assertEqual(fields[2][:3],('Recipe type','Upgrade',5))

    def test_preview(self):
        self.assertEqual(previews.sprite_id('field_general'),-1666802816)
        for ref in ('../outside.png','C:/outside.png','//server/remote','..\\file'):
            self.assertRaises(ValueError,previews.clean,ref)
        with tempfile.TemporaryDirectory() as work:
            p=Path(work)/'file.png'
            Image.new('RGBA',(100,150),'orange').save(p)
            obj=dict(path=p.name,sha=hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertEqual(previews.preview(None,p.parent,'a',obj,75)[0].size,(50,75))
            p.write_bytes(b'changed')
            self.assertIsNone(previews.preview(None,p.parent,'a',obj)[0])
            p.unlink()
            self.assertIsNone(previews.preview(None,p.parent,'a',obj)[0])

class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory(dir=engine.APP)
        cls.addClassCleanup(tmp.cleanup)
        home=Path(tmp.name)
        cls.data=home/'history'
        roots=[home/s for s in 'ABC']
        for i,p in enumerate(roots):
            p.mkdir()
            (p/f'move{i}.mtalent').write_text(source(1,f'myValue {i}\nmyTarget {2:032X}\n'+('myFlag TRUE' if i==1 else '')),encoding='utf8')
            (p/'fixed.mgearset').write_text('include "extra.juice"\n'+source(2,f'myIcon "image{i}"','GearSet'),encoding='utf8')
            (p/'extra.juice').write_text(source(8,f'myDuplicate {7:032X}'),encoding='utf8')
            for n in (1,2):(p/f'dup{n}.mtalent').write_text(source(7,f'myIndex {n}'),encoding='utf8')
            (p/'other.bin').write_bytes(b'\0\0'+bytes([i]))
            if i:(p/'named.mitem').write_text(source(5,'myIsNamed TRUE','Item'),encoding='utf8')
            (p/'swap.mitem').write_text(source(100+i,'','Item'),encoding='utf8')
        cls.key='u:'+f'{1:032X}'
        cls.runs=[]
        for i in range(2):
            run=engine.run(roots[i:i+2],list('ABC'[i:i+2]),'Game Files',data=cls.data)
            folder=run['directory']
            cls.runs.append(folder)
            fingerprint=lambda:hashlib.sha256((folder/'Index.sqlite3').read_bytes()).digest()
            old=fingerprint()
            insights.build(folder)
            assert fingerprint()==old and insights.ready(folder)
        cls.db=insights.open_cache(cls.runs[0])
        cls.addClassCleanup(cls.db.close)

    def test_rename(self):
        r=insights.item(self.db,self.key)
        self.assertIn('Moved',r['tags'])
        self.assertEqual(r['changes'][0]['delta'],'+1')
        self.assertEqual(monitor.objects(self.db,'Balance',term='move0')[0],1)
        self.assertEqual(monitor.objects(self.db,'New','Named Item')[0],1)
        self.assertEqual(monitor.objects(self.db,'Presentation only')[0],1)

    def test_graph(self):
        link=insights.relations(self.db,self.key)[0]
        self.assertEqual((link['direction'],link['lines']),('out',[4,4]))
        target=insights.relations(self.db,link['k'],True)
        self.assertEqual({s['direction'] for s in target},{'out','in'})
        self.assertTrue(any(t['kind']=='include' for t in target))

    def test_duplicate(self):
        r=insights.item(self.db,'p:dup1.mtalent')
        self.assertTrue(r['a']['duplicate'])
        self.assertIn('Review',r['tags'])
        link=insights.relations(self.db,'u:'+f'{8:032X}')[0]
        self.assertTrue(link['k'].startswith('?:'))
        self.assertIn('ambiguous',link['kind'])
        self.assertIn('Review',insights.item(self.db,'u:'+f'{101:032X}')['tags'])

    def test_watch(self):
        with closing(monitor.watchdb(self.data)) as w:
            monitor.save(w,self.key,insights.item(self.db,self.key),'MYflag','note')
        with closing(monitor.watchdb(self.data)) as w,lookup.connection(self.runs[0]/'Index.sqlite3',Event()) as raw:
            entry=list(monitor.entries(self.db,raw,w))[0]
            self.assertEqual((entry['note'],entry['status']),('note','no → yes'))
            self.assertEqual([r[2] for r in monitor.timeline(self.data,self.key,'myFlag')],['yes → no','no → yes'])
            monitor.remove(w,self.key)
            self.assertEqual(list(monitor.entries(self.db,raw,w)),[])
            r=monitor.get(self.db,raw,'f:other.bin')
            self.assertEqual(monitor.outcome(raw,r,'abc'),'? → ?')
            self.assertEqual(monitor.outcome(raw,r,''),'Changed')
            self.assertEqual(monitor.outcome(raw,None,''),'Not recorded')

    def test_abort(self):
        stop=Event()
        self.assertRaises(engine.Cancelled,insights.build,self.runs[0],stop,lambda n,s:stop.set())
        self.assertTrue(insights.ready(self.runs[0]))
        self.assertFalse(list(self.runs[0].glob('.analysis-*')))

    def test_groups(self):
        records=monitor.buckets(self.db)
        self.assertEqual(next(r['modified'] for r in records if r['ext']=='.bin'),1)

if __name__=='__main__':unittest.main()
