"""Portable tests for local cosmetic image references."""
import hashlib
from pathlib import Path
import sqlite3,tempfile,unittest
from unittest.mock import patch
from threading import Event
from PIL import Image
import cosmetics,previews


class CosmeticTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.raw=self.base/'B'/'raw_files'
        self.raw.mkdir(parents=True)
        self.images=self.raw.parent/'images'
        self.images.mkdir()
        self.ref='hunter/baked/icons/one.dds'
        self.obj=dict(icon=self.ref,category='Cosmetic')
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        for side in 'ab':
            self.db.execute(f'create table {side}(path text,sha blob)')

    def make(self,name):
        p=self.images/name
        p.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGBA',(100,50)).save(p)
        return p

    def test_shortened(self):
        image=self.make('icons/one.png')
        self.assertIsNone(previews.image_path(self.raw,self.ref))
        self.assertEqual(previews.variants(None,self.raw,'b',self.obj)[0]['path'],image)
        pic,_=previews.preview(None,self.raw,'b',self.obj,20)
        self.assertEqual(pic.size,(20,10))
        self.assertEqual(previews.variants(None,self.base/'A','a',self.obj),[])

    def test_ambiguity_and_exact_priority(self):
        self.make('icons/one.png')
        self.make('one.png')
        self.assertEqual(previews.variants(None,self.raw,'b',self.obj),[])
        exact=self.make('hunter/baked/icons/one.png')
        self.assertEqual(previews.variants(None,self.raw,'b',self.obj)[0]['path'],exact)

    def test_paths(self):
        self.make('one.png')
        for bad in ['../one.dds','//host/share/one.dds','D:/one.dds',r'\one.dds','a/../../one.dds']:
            self.assertEqual(previews.variants(None,self.raw,'b',dict(icon=bad)),[])

    def test_indexed_hash(self):
        path=self.make('one.png')
        sha=hashlib.sha256(path.read_bytes()).digest()
        self.db.execute('insert into b values(?,?)',('images/one.png',sha))
        self.db.execute('insert into a values(?,?)',('images/one.png',b'incorrect'))
        self.assertEqual(len(previews.variants(self.db,self.raw.parent,'b',self.obj)),1)
        self.assertEqual(previews.variants(self.db,self.raw.parent,'a',self.obj),[])
        path.write_bytes(b'changed')
        self.assertEqual(previews.variants(self.db,self.raw.parent,'b',self.obj),[])

    def test_fields(self):
        self.make('one.png')
        self.make('two.png')
        obj=dict(doc=5,category='Outfit')
        body='myImage = "one.dds"\nmySpotlightImage "two.dds"\nmyLargeSpotlightTexture "two.dds"'
        with patch('previews.direct',return_value=body):
            choices=previews.variants(self.db,self.raw,'b',obj)
            self.assertEqual([(v['label'],v['line']) for v in choices],[('Bundle',1),('Spotlight',2)])
        with patch('previews.direct',return_value=body+'\nmyImage "two.dds"'):
            self.assertEqual([v['label'] for v in previews.variants(self.db,self.raw,'b',obj)],['Spotlight'])

    def test_corrupt_image(self):
        (self.images/'one.png').write_bytes(b'broken')
        self.assertIsNone(previews.preview(None,self.raw,'b',self.obj)[0])

    def test_gallery(self):
        self.make('one #1.png')
        self.db.execute('create table objects(k text,category text,status text,name text)')
        self.db.execute("insert into objects values('k','Cosmetic','B only','Test')")
        obj=dict(self.obj,icon='one #1.dds',name='</script><img>',typ='ArmorItem',uid='uid',path='test')
        with patch('insights.item',return_value={'b':obj}),patch('insights.metadata',return_value={'labels':['A','B']}):
            output=cosmetics.build(self.base,self.db,None,self.raw,Event())
            text=output.read_text('utf8')
            self.assertNotIn(obj['name'],text)
            self.assertIn('B/images/one%20%231.png',text)
            self.assertNotIn(str(self.base),text)
            self.db.execute("update objects set status='A only'")
            with self.assertRaises(ValueError):
                cosmetics.build(self.base,self.db,None,self.raw,Event())
            self.assertEqual(output.read_text('utf8'),text)


if __name__=='__main__':unittest.main()
