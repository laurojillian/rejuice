"""Portable tests for the file-level chart before the secondary index exists."""
from pathlib import Path
import tempfile
from threading import Event
import unittest
import engine, lookup, file_chart, insights
from viewer import Evidence
from test_analysis import source


class FileChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(dir=engine.APP)
        cls.addClassCleanup(temp.cleanup)
        home=Path(temp.name)
        roots=[home/'a',home/'b']
        for side,root in enumerate(roots):
            root.mkdir()
            values=[.85,.85,.85] if not side else [.8,.8,.8]
            def layout(v):
                data='myLayoutType Any\nmyReplaceValues\n{\n'
                for n,x in enumerate(v):
                    data+=f'PrototypeLayoutReplaceValueEntry "New PrototypeLayoutReplaceValueEntry ({n})"\n{{\nmyPercentage {x}\nmyPercentagePvP 0\n}}\n'
                return source(42,data+'}','PrototypeLayout')
            (root/'layout.mitem').write_text(layout(values),'utf8')
            (root/'order.mitem').write_text(layout([.2,.4] if side else [.4,.2]),'utf8')
            (root/'plain.txt').write_text('Text '+str(side),'utf8')
            (root/'new.mitem').write_text(source(55+side,f'myValue {side}','Item'),'utf8')
            attrs=[('19373B006A7B034500158DE094F1125B',[.13,.85]),('19373B006A7B034500158DE16DDFEA18',[30,20])]
            text='\n'.join(f'BonusAttributeRef x{i}\n{{\nmyAttributeUID {uid}\nmyValue {v[side]}\n}}' for i,(uid,v) in enumerate(attrs))
            (root/'example.mtalent').write_text(source(2,text),'utf8')
        cls.folder=Path(engine.run(roots,['Before','After'],'Game Files',data=home/'data')['directory'])

    def chart(self,name,full=False):
        stop=Event()
        with lookup.connection(self.folder/'Index.sqlite3',stop) as raw:
            q=lookup.Query(name,'Path','Changed')
            self.assertEqual(lookup.lookup(raw,q,stop),1)
            ev=Evidence(raw,lookup.page(raw,0)[0],q,stop)
            return file_chart.prepare(self.folder,raw,ev,stop,full)

    def test_schematic(self):
        item,_=self.chart('layout.mitem')
        rows=item['sections'][0]['rows']
        self.assertEqual([r['label'] for r in rows if r['changed']],['Replacement value 1','Replacement value 2','Replacement value 3'])
        self.assertEqual(file_chart.delta(rows[0]),('−5 pp','−5.88% relative'))
        self.assertEqual(sum(r['mode']=='PvP' and not r['changed'] for r in rows),3)
        self.assertFalse(insights.base_ready(self.folder))

    def test_no_guessing(self):
        for name in ('plain.txt','new.mitem','order.mitem'):
            with self.subTest(name):
                self.assertIsNone(self.chart(name))

    def test_offline(self):
        path=self.chart('layout.mitem',True)
        self.assertEqual(path.name,'File-Chart.html')
        text=path.read_text('utf8')
        self.assertIn('Replacement value 3',text)
        self.assertNotIn('__DATA__',text)

    def test_stack_units(self):
        entry,_=self.chart('example.mtalent')
        rate,cap=file_chart.stack_pair(entry['sections'][0]['rows'])
        self.assertEqual(file_chart.delta(rate)[0],'+72 pp')
        self.assertEqual(file_chart.delta(cap)[0],'−10')
        self.assertEqual([rate[s]['value']*cap[s]['value'] for s in 'ab'],[390,1700])
        cap['a']=None
        self.assertIsNone(file_chart.stack_pair([rate,cap]))


if __name__=='__main__':unittest.main()
