"""Portable fixtures for local reference tracing and offline report generation."""
from pathlib import Path
from threading import Event
import hashlib
import tempfile
import unittest

import balance, engine, insights, linked, lookup, monitor
from test_analysis import source


def ref(field,n):
    return f'{field} < uid={123:032X} > = record {n:032X}'


def alias(uid,name):
    return f'PreattachedModDefinition entry < uid={uid:032X} >\n{{\nmyMods\n{{\nstring "New string (0)" {name}\n}}\n}}\n'


def config(link,talent):
    return 'ItemGenerationConfig name\n{\n'+ref('myItemGenerationConfigLink',link)+'\n'+ref('myPresetTalent',talent)+'\n}\n'


def key(n):
    return f'u:{n:032X}'


class Linked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(dir=engine.APP)
        cls.addClassCleanup(temp.cleanup)
        home=Path(temp.name)
        cls.sources=[home/'a',home/'b']
        for i,p in enumerate(cls.sources):
            p.mkdir()
            def put(name,text):
                (p/name).write_text(text,'utf8')
            put('ability.mtalent',source(1,f'myDamage {10+i}\n'+ref('myCycle',2)))
            put('parent.mgearset',source(2,ref('myTalent',1),'GearSet'))
            put('one.mgearset',source(3,ref('myTalent',1) if i else '','GearSet'))
            put('includes.mgearset','include "ability.mtalent"\n'+source(4,'','GearSet'))
            put('other.mtalent',source(5,'myDamage 3'))
            put('group.mitemgenerationconfigs',config(6,1)+config(7,5)+config(22,5+i*18))
            for n in (6,7,22):
                put(f'link{n}.mitemgenerationconfiglink',source(n,'','ItemGenerationConfigLink'))
                put(f'gear{n}.mitem',source(n+2,ref('myItemGenerationConfig',n),'ArmorItem'))
            put('steady.mtalent',source(23,'myDamage 99'))
            put('part.mitem',source(10,'myAttributeBonuses\n{\nBonusAttributeRef CritDamage\n{\n'
                'myAttributeUID 4F5DDEA253EB6DD100001F292673DC62\nmyValue '+('0.45' if i==0 else '0.12')+'\n}\n}','WeaponModifierItem'))
            put('slots.mpreattachedmoddefinition',alias(101,'Example10')+alias(102,'Example10')+
                alias(102,'Example10')+alias(103,'Example'+str(16+i)))
            for n in (11,12,13):
                put(f'item{n}.mitem',source(n,ref('myPreattachedMods',n+90),'WeaponItem'))
            for n in (16,17):
                put(f'other{n}.mitem',source(n,'myValue 1','WeaponModifierItem'))
            put('copy1.mtalent',source(14,f'myDamage {10+i}'))
            put('copy2.mtalent',source(14,f'myDamage {11+i}'))
            put('dup.mgearset',source(15,ref('myTalent',14),'GearSet'))
            put('bundle.mitem',source(18,ref('myItem',11),'BundleItem'))
            put('pvp.mtalent',source(19,'myDamagePvP '+str(i)))
            put('pvp.mgearset',source(20,ref('myTalent',19),'GearSet'))
            put('both.mgearset',source(21,ref('myTalent',1)+'\nmyBonus '+str(i),'GearSet'))
        cls.folder=engine.run(cls.sources,['Earlier','Later'],'Game Files',data=home/'Data')['directory']
        cls.folder=Path(cls.folder)
        cls.fingerprint=hashlib.sha256((cls.folder/'Index.sqlite3').read_bytes()).digest()
        insights.build(cls.folder)
        cls.db=insights.open_cache(cls.folder)
        cls.addClassCleanup(cls.db.close)

    def obj(self,n):
        return insights.item(self.db,key(n))

    def test_uid_and_cycle(self):
        r=self.obj(2)
        self.assertEqual(r['a']['sha'],r['b']['sha'])
        self.assertEqual([x['k'] for x in r['linked']],[key(1)])
        self.assertEqual(r['linked'][0]['paths']['b'][0]['line'],3)
        self.assertEqual(monitor.outcome(None,r,''),'Linked changes')
        self.assertNotIn('linked',self.obj(1))
        self.assertNotIn('linked',self.obj(4))
        self.assertNotIn('linked',self.obj(15))

    def test_scoped_config(self):
        self.assertEqual(len(self.obj(8)['linked'][0]['paths']['b']),2)
        self.assertNotIn('linked',self.obj(9))
        self.assertEqual({x['k'] for x in self.obj(24)['linked']},{key(5),key(23)})

    def test_alias(self):
        link=self.obj(11)['linked'][0]
        self.assertEqual(link['k'],key(10))
        self.assertEqual(link['paths']['a'][1]['value'],'Example10')
        self.assertNotIn('linked',self.obj(12))
        self.assertEqual({x['k'] for x in self.obj(13)['linked']},{key(16),key(17)})
        graph=insights.relations(self.db,key(11))
        self.assertTrue(any(x['k']==key(10) and x['lines']==[3,3] for x in graph))

    def test_one_side(self):
        link=self.obj(3)['linked'][0]
        self.assertEqual(list(link['paths']),['b'])
        self.assertFalse(link['balance'])
        self.assertFalse(balance.sections(self.obj(1),None,[],link['paths'])[0]['rows'])

    def test_filters(self):
        find=lambda *args:{v['k'] for v in monitor.objects(self.db,*args)[1]}
        self.assertIn(key(2),find('Balance','Gear Set','Base','myDamage'))
        self.assertIn(key(20),find('Balance','Gear Set','PvP'))
        self.assertNotIn(key(20),find('Balance','Gear Set','Base'))
        self.assertNotIn(key(2),find('Unchanged'))
        self.assertNotIn(key(18),find('Balance'))
        self.assertIn(key(18),find('Linked changes'))
        self.assertIn(key(21),find('Numeric changes'))
        self.assertIn(key(21),find('Linked changes'))
        self.assertEqual(len(self.obj(21)['changes']),1)

    def test_report_and_escaping(self):
        with lookup.connection(self.folder/'Index.sqlite3',Event()) as raw:
            report=balance.Report(self.db,raw,self.sources)
            row=report.entry(key(11))['sections'][0]['rows'][0]
            self.assertEqual((row['kind'],row['a']['value'],row['b']['value']),('crit',45,12))
            report.icons['injection']='</script><script>window.injected=true</script>'
            text=report.render(key(11))
            self.assertEqual(text.count('</script>'),1)
            self.assertNotIn('__DATA__',text)
            self.assertIn('Earlier',text)
            self.assertEqual(balance.write(self.folder,text).read_text('utf8'),text)

    def test_cached_scan(self):
        old=(self.folder/insights.NAME).stat().st_mtime_ns
        stop=Event()
        self.assertRaises(engine.Cancelled,insights.build,self.folder,stop,lambda n,s:stop.set())
        self.assertTrue(insights.ready(self.folder))
        (self.folder/linked.NAME).write_text('{}','utf8')
        self.assertFalse(insights.ready(self.folder))
        insights.build(self.folder)
        self.assertTrue(insights.ready(self.folder))
        self.assertEqual((self.folder/insights.NAME).stat().st_mtime_ns,old)
        self.assertEqual(hashlib.sha256((self.folder/'Index.sqlite3').read_bytes()).digest(),self.fingerprint)


if __name__=='__main__':unittest.main()
