"""Local export tests using synthetic definitions and no personal data."""
import base64,gzip,json,re,tempfile,threading,unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import engine,insights,lookup,studio
from test_versions import fixture,TRIAL


class Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.data,_,cls.runs=fixture(Path(cls.temp.name))
        cls.stop=threading.Event()
        folder=cls.runs[0]
        with closing(insights.open_cache(folder)) as db,lookup.connection(folder/'Index.sqlite3',cls.stop) as raw:
            report=studio.write(folder,db,raw,cls.stop,TRIAL)
        cls.html=report.read_text('utf8')
        content=re.search(r"atob\('([\w+/=]+)'\)",cls.html)[1]
        cls.packet=json.loads(gzip.decompress(base64.b64decode(content)))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_comparison(self):
        p=self.packet
        self.assertEqual(p['labels'],['Y8S4 PTS','Y8S4 Live'])
        t=next(e for e in p['entries'] if e['key']==TRIAL)
        self.assertEqual(t['family'],'Talent')
        self.assertEqual((t['fields'][0]['a'],t['fields'][0]['b']),('2','4'))
        self.assertEqual(p['selected'],TRIAL)
        self.assertEqual(p['versions'][t['seen']][0],'Y8S4 PTS')

    def test_local_only(self):
        self.assertIn('Content-Security-Policy',self.html)
        self.assertNotIn('__PACKET__',self.html)
        self.assertNotIn('__SCRIPT__',self.html)
        self.assertNotIn('fetch(',self.html)
        self.assertNotIn(str(self.data),json.dumps(self.packet))
        self.assertIn('data:image/svg+xml;base64',self.html)

    def test_document_escaping(self):
        with tempfile.TemporaryDirectory() as name,patch.object(studio,'collect',return_value={}):
            injected='</script><script>unexpected()</script>'
            path=studio.write(name,None,None,self.stop,injected)
            self.assertNotIn(injected,path.read_text('utf8'))

    def test_cancel_keeps_previous(self):
        with tempfile.TemporaryDirectory() as name,patch.object(studio,'collect',return_value={}):
            path=Path(name)/studio.FILE
            path.write_bytes(b'old')
            stop=threading.Event()
            with self.assertRaises(engine.Cancelled):studio.write(name,None,None,stop,progress=lambda t:stop.set())
            self.assertEqual(path.read_bytes(),b'old')
            self.assertEqual(list(path.parent.iterdir()),[path])

    def test_templates(self):
        for category,family in [('Gear Set','Gear set'),('Outfit','Cosmetic'),('Schematic','Schematic'),('Exotic','Exotic'),('Blueprint','Blueprint')]:
            self.assertEqual(studio.template_for({'typ':'Item'},category),family)
        self.assertEqual(studio.template_for({'typ':'WeaponItem'},'Named Item'),'Weapon')

    def test_source_leads(self):
        sources=studio.source_index(dict(nodes={'npc':{'cat':'NPC'},'cache':{'path':'hunter/cache'}},
          links=[['npc',1,'myLootTable','cache','']],tables={'cache':{'groups':[],'slots':[{'items':['yes','no']}]}},
          audits={'cache':{'blocked':['no']}}))
        self.assertEqual(sources['yes'],{'Cache','NPC'})
        self.assertFalse(sources.get('no'))

    def test_missing_icons(self):
        self.assertEqual(studio.image(None,{},'b',dict(category='Item'),{}),'')
        with patch.object(studio.previews,'preview',side_effect=OSError('missing')):
            self.assertEqual(studio.image(None,{'b':Path('missing')},'b',dict(category='Item',icon='test.dds'),{}),'')

    def test_missing_history(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(studio.history(Path(t)/'none'),({},[]))

if __name__=='__main__':unittest.main()
