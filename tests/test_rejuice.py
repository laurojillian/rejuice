"""Regression cases for the .rejuice scanner. No game files required."""
from pathlib import Path
import tempfile
import json
import sqlite3
import unittest
from unittest.mock import patch
from threading import Event
import engine
from layouts import parse,compare
from reports import displays

ATTR='1EAD79866AB4D86A0003DB42D79B6D55'
def block(name,raw,pvp='0.1'):
    return f'''PrototypeLayoutAddAttributeEntry "{name}"
{{
myAttributeUID {ATTR}
myValue {raw}
myValuePvP {pvp}
}}'''

def layout(raw='0.035',uid='A'*32,name='Test',pvp='0.1',blocks=None,flags=''):
    entries=blocks if blocks is not None else block('Bonus',raw,pvp)
    return f'''PrototypeLayout example < uid={uid} >
{{
myUIName "text = \\"{name}\\""
myLayoutType GearSet
{flags}
myAddAttributes
{{
{entries}
}}
}}'''

def item(text):
    return {'object':parse(text),'sha':engine.hashlib.sha256(text.encode()).hexdigest(),'lines':text.splitlines()}

def pair(x,y):
    return compare({'x':item(x)},{'x':item(y)})[0]

class LayoutTests(unittest.TestCase):
    def test_move(self):
        f=item(layout())
        r=compare({'x':f},{'y':f})[0]
        self.assertTrue(r['moved'])
        self.assertFalse(r['modified'])

    def test_many_uids(self):
        f=item(layout())
        rows=compare({'a':f,'b':f},{'c':f})
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r['duplicate'] and not r['changed'] for r in rows))

    def test_order_and_repeat(self):
        x,y=block('H1','0.2'),block('H2','0.3')
        r=pair(layout(blocks=x+'\n'+y),layout(blocks=y+'\n'+x))
        self.assertEqual(len(r['a']['values']),4)
        self.assertFalse(r['changed'])
        with self.assertRaises(ValueError):parse(layout(blocks=x+'\n'+x))

    def test_position(self):
        def series(nums):
            return layout(blocks='\n'.join('PrototypeLayoutReplaceValueEntry "Slot '+str(i)+'"\n{\nmyPercentage '+n+'\n}' for i,n in enumerate(nums)))
        r=pair(series(['0.1','0.2']),series(['0.2','0.1']))
        self.assertTrue(r['uncertain'])
        self.assertFalse(r['changed'])
        self.assertTrue(pair(series(['0.1']),series(['0.1','0.2']))['uncertain'])

    def test_identical_and_format(self):
        r=pair(layout('0.0350'),layout('3.5e-2'))
        self.assertTrue(r['modified'])
        self.assertFalse(r['changed'])
        self.assertEqual(len(pair(layout('0.0000000000000000001'),layout('0'))['changed']),1)
        self.assertFalse(pair(layout(),layout())['modified'])

    def test_null_pvp_and_false(self):
        r=pair(layout('0'),layout('0.1',pvp='0',flags='myIsDestroyableFlag FALSE'))
        displays(r)
        self.assertEqual(len(r['changed']),2)
        self.assertTrue(r['flag'])
        self.assertIsNone(r['deltas'][r['changed'][0]]['rel'])
        self.assertTrue(r['changed'][1].endswith('PvP'))
        missing=pair(layout().replace('myValuePvP 0.1',''),layout(pvp='0'))
        self.assertEqual(len(missing['changed']),1)
        self.assertFalse(pair(layout(flags='myIsDestroyableFlag TRUE'),layout(flags='myIsDestroyableFlag FALSE'))['flag'])

    def test_reverse(self):
        x,y=layout('0.035'),layout('0.06')
        for l,h,d in ((x,y,'+2.5 PP'),(y,x,'-2.5 PP')):
            r=pair(l,h)
            displays(r)
            self.assertEqual(r['deltas'][r['changed'][0]]['text'],d)

    def test_broken(self):
        for raw in ('NaN','FALSE','Infinity','1e9999','??'):
            with self.assertRaises(ValueError):parse(layout(raw))
        with self.assertRaises(ValueError):parse(layout()[:-2])

class Runs(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=engine.APP)
        self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name)
        self.roots=[base/t/'raw_files' for t in ('Ä One','二 B')]
        self.data=base/'db'
        self.dirs=[p/engine.SUB for p in self.roots]
        for d in self.dirs:
            d.mkdir(parents=True)
            (d/'prototype_layout_1.mitem').write_text(layout(),encoding='utf-8')

    def scan(self,**kw):
        return engine.run(self.roots,['A','B'],engine.PROFILES[1],data=self.data,**kw)

    def test_extra_missing_binary(self):
        (self.dirs[0]/'left').write_bytes(b'\0\0')
        (self.dirs[1]/'right').write_text('b')
        for i,d in enumerate(self.dirs):
            (d/'opaque.dat').write_bytes(bytes([0,i]))
            (d/'nested').mkdir()
            (d/'nested'/str(i)).write_text('skip')
        s=self.scan()
        self.assertEqual(s['stats']['counts'],[1,1,1,1,0])
        self.assertEqual(len(engine.history(self.data)),1)

    def test_cancellation(self):
        first=self.scan()
        old=(first['directory']/'Rejuice.html').read_bytes()
        for limit in [0,41,86,93]:
            event=Event()
            with self.assertRaises(engine.Cancelled):
                self.scan(stop=event,progress=lambda n,msg:event.set() if n>=limit else None)
            self.assertEqual(len(engine.history(self.data)),1)
            self.assertEqual((first['directory']/'Rejuice.html').read_bytes(),old)
        self.assertFalse(list(self.data.glob('.work-*')))
        self.assertNotEqual(first['id'],self.scan()['id'])

    def test_io_error(self):
        actual=engine.readfile
        def fake(path,stop):
            if path.parent==self.dirs[1]:raise PermissionError('synthetic')
            return actual(path,stop)
        with patch.object(engine,'readfile',fake):
            r=self.scan()
        self.assertEqual(r['stats']['counts'],[0,0,0,0,1])
        self.assertEqual(r['stats']['errors'],1)
        self.assertIn('synthetic',(r['directory']/'Findings.md').read_text(encoding='utf-8'))

    def test_changing_directory(self):
        def change(n,msg):
            if n>45:
                (self.dirs[0]/"changed").write_text("extra")
        with self.assertRaises(ValueError):self.scan(progress=change)
        self.assertEqual(engine.history(self.data),[])

    def test_empty_missing(self):
        (self.dirs[0]/'prototype_layout_1.mitem').unlink()
        with self.assertRaises(ValueError):self.scan()
        self.dirs[0].rmdir()
        with self.assertRaises(ValueError):self.scan()

    def test_incomplete(self):
        (self.dirs[0]/'prototype_layout_1.mitem').write_text('oops')
        r=self.scan()
        self.assertEqual(r['stats']['errors'],1)
        self.assertEqual(r['stats']['pairs'],0)
        self.assertEqual(r['stats']['ambiguous'],1)

    def test_script(self):
        evil='</script><img src=x onerror=alert(1)>'
        for d in self.dirs:
            (d/'prototype_layout_1.mitem').write_text(layout(name=evil))
        r=self.scan()
        text=(r['directory']/'Rejuice.html').read_text(encoding='utf-8')
        self.assertNotIn(evil,text)
        self.assertEqual(text.count('</script>'),1)
        self.assertIn("connect-src 'none'",text)

    def test_untrusted_root(self):
        for name in ('',r'\\server\share','relative'):
            with self.assertRaises(ValueError):engine.folder(name)
        with patch.object(engine,'reparse',return_value=True):
            with self.assertRaises(ValueError):self.scan()

if __name__=='__main__':unittest.main(verbosity=2)
