"""Temporary A/B fixtures for Blueprint → crafted item → set resolution."""
from pathlib import Path
import tempfile
import unittest
import engine, insights, monitor
from test_analysis import source


def ref(field,uid):
    return f'    {field} < uid={100:032X} > = definition {uid:032X}'


def named(name):
    return 'myUIName "text = \\"'+name+'\\""'


class Blueprints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(dir=engine.APP)
        cls.addClassCleanup(temp.cleanup)
        home=Path(temp.name)
        folders=[home/'a',home/'b']
        for side,folder in enumerate(folders):
            folder.mkdir()
            def put(path,i,typ,*lines):
                (folder/path).write_text(source(i,'\n'.join(lines),typ),'utf8')
            put('part.mitem',1,'ArmorItem',named('Runner'),ref('myGearBrand',5))
            put('recipe.mitem',2,'CraftingBlueprintItem',named('Runner Recipe'),ref('myCraftedItem',1))
            put('gearbrand_set_one.mgearbrand',5,'GearBrand',named('Legacy'))
            if not side:
                put('gear_set_one.mgearset',3,'GearSet',named('Original'),ref('Item Mask',1))
            else:
                put('gear_brand_set_new.mgearset',4,'GearSet',named('Updated'),ref('ArmorItem "Named Mask"',1))
                put('new.mitem',6,'CraftingBlueprintItem',ref('myCraftedItem',1))
            put('other.mitem',7,'ArmorItem',ref('myGearBrand',8))
            put('other_recipe.mitem',9,'CraftingBlueprintItem',ref('myCraftedItem',7))
            put('other.mgearbrand',8,'GearBrand',named('Standalone'))
            put('ambiguous.mitem',10,'ArmorItem')
            put('two_sets.mitem',11,'CraftingBlueprintItem',ref('myCraftedItem',10))
            for n in (12,13):
                put(f'gear_set_{n}.mgearset',n,'GearSet',named('Conflict'),ref('Item Chest',10))
                put(f'dup_{n}.mitem',14,'ArmorItem')
            put('duplicate.mitem',15,'CraftingBlueprintItem',ref('myCraftedItem',14))
            put('missing.mitem',16,'CraftingBlueprintItem',ref('myCraftedItem',999))
            put('plain.mitem',17,'ArmorItem','myQuality Exotic')
            put('plain_recipe.mitem',18,'CraftingBlueprintItem',ref('myCraftedItem',17))
            put('random.mitem',19,'CraftingBlueprintItem',ref('myCraftedItem',1),ref('myCraftedItem',7))
            put('unrelated.mitem',20,'CraftingBlueprintItem',ref('Item Other',1))
        run=engine.run(folders,['A','B'],'Game Files',data=home/'Data')
        insights.build(run['directory'])
        cls.db=insights.open_cache(run['directory'])
        cls.addClassCleanup(cls.db.close)

    def obj(self,n):
        return insights.item(self.db,f'u:{n:032X}')

    def test_paired_sets(self):
        r=self.obj(2)
        self.assertEqual(r['displayName'],'Runner Recipe')
        a,b=[r['blueprint'][s]['set'] for s in 'ab']
        self.assertEqual((a['type'],a['name']),('Gear Set','Original'))
        self.assertEqual((b['type'],b['name']),('Brand Set','Updated'))
        self.assertEqual(b['line'],4)
        self.assertEqual(r['blueprint']['b']['item']['line'],4)
        self.assertEqual(monitor.objects(self.db,'All','Blueprint',term='Original')[0],1)

    def test_new_and_search(self):
        for word in ('updated','Runner','brand set','Example6'):
            count,rows=monitor.objects(self.db,'New','Blueprint',term=word)
            self.assertEqual(count,1)
            self.assertEqual(rows[0]['name'],'Example6')
            self.assertEqual(rows[0]['displayName'],'Runner Blueprint')
            self.assertEqual(rows[0]['caption'],'Brand Set · Updated')
        self.assertNotIn('a',self.obj(6)['blueprint'])

    def test_direct_brand(self):
        record=self.obj(9)['blueprint']['b']
        self.assertEqual(record['set']['via'],'myGearBrand')
        self.assertEqual(record['set']['name'],'Standalone')

    def test_unreliable_links(self):
        for n in (11,15,16,19):
            with self.subTest(n):
                info=self.obj(n)['blueprint']['b']
                self.assertIn('review',info)
                self.assertNotIn('set',info)

    def test_no_invented_sets(self):
        self.assertNotIn('set',self.obj(18)['blueprint']['b'])
        self.assertEqual(self.obj(20)['blueprint']['b'],{})


if __name__=='__main__':unittest.main()
