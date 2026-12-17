"""Offline rule and output checks. No personal comparison is required."""
import base64,gzip,json,re,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import engine,loot

RULE="""include ./base.juice
LootTable Test
{
  LootGroup Heroic : "Difficulty/Heroic"
  {
    myDropChancePercentage 50.0
    myLootItemList
    {
      LootItem Main
      {
        myDropWeight 3.0
        myIncludeLootTags
        {
          LootTagsAND Pair
          {
            ItemTag One Named
            ItemTag Two Gear
          }
          ItemTag Alt Other
        }
        myExcludeTags
        {
          ItemTag Exception Disabled
        }
      }
    }
    myBackupItemList
    {
      LootItem Backup
      {
        myIncludeTags
        {
          ItemTag Core Prototype_Core_Resource
        }
      }
    }
  }
}
"""
CHART="""LootQualityChart Test
{
 myMinLevel 40
 LootQualityChartElement Only
 {
   myQuality Prototype
   myDropChance 100.0
 }
}
"""


class Loot(unittest.TestCase):
    def setUp(self):
        self.table=loot.examine(RULE,'hunter/tables/test.mloottable')
        self.rule,self.backup=self.table['slots']

    def test_group_scope(self):
        group=self.table['groups'][0]
        self.assertEqual(self.table['imports'],['hunter/tables/base.juice'])
        self.assertEqual(group['parent'],'Difficulty/Heroic')
        self.assertEqual(group['chance'],'50.0')
        self.assertEqual(self.rule['weight'],'3.0')
        self.assertNotIn('chance',self.rule)
        self.assertEqual(group['slots'],[9,RULE.splitlines().index('      LootItem Backup')+1])
        self.assertTrue(self.backup['fallback'])
        self.assertFalse(self.rule['fallback'])

    def test_tag_selection(self):
        idx={'Named':{'a','b','c'},'Gear':{'b','c'},'Disabled':{'c'},'Other':{'d'}}
        self.assertEqual(loot.matching(self.rule,idx),(['b','d'],['c']))
        self.assertEqual(loot.matching(self.rule,{'Gear':{'a'}}),([],[]))
        self.assertEqual(loot.matching(self.backup,idx),([],[]))

    def test_condition_scope(self):
        t=loot.examine(RULE.replace('myDropWeight 3.0','LootConditionIsInDarkZone DZ\n{\nmyIsNegated TRUE\n}'))
        self.assertTrue(t['slots'][0]['outsideDZ'])
        self.assertNotIn('outsideDZ',t['slots'][1])

    def test_only_single_quality_is_conclusive(self):
        chart=loot.quality_chart('chart',CHART)
        self.assertEqual(chart['quality'],'Prototype')
        self.assertEqual(chart['proof'][0],['chart',3,'myMinLevel 40'])
        for text in (CHART*2,CHART.replace('100.0','95'),CHART.replace('myQuality','myOther'),''):
            self.assertIsNone(loot.quality_chart('chart',text))

    def test_default_must_be_unambiguous(self):
        schema='class Item\n{\nItemQuality myQuality Black\n}\nclass PrototypeLayout : Item\n{\n}'
        self.assertEqual(loot.defaults('schema',schema),['schema',3,'ItemQuality myQuality Black'])
        for text in (schema*2,schema.replace(' : Item',''),schema[:-1]+'ItemQuality myQuality Orange\n}'):
            self.assertIsNone(loot.defaults('schema',text))

    def test_costs_by_bracket(self):
        field='myCurrencyDefinition < uid='+'A'*32+' > = Materials '+'b'*32
        text='CraftingCurrencyDefinition Test\n{\nmyTag Gear\nCraftingCurrencyQuality Trial\n{\nmyQuality Orange\n'+field+'\nBracketedCraftingValueFormula 1+\n{\nmyA 0.0\nmyB 0.0\nmyC 3.0\n}\n}\n}'
        self.assertEqual(loot.ref(field),'B'*32)
        row=loot.parse_costs('craft',text)['Gear','Orange'][0]
        self.assertEqual([row['currency'],row['bracket'],row['amount']],['Materials','1+','3'])
        row=loot.parse_costs('craft',text.replace('myB 0.0','myB 2.0'))['Gear','Orange'][0]
        self.assertEqual(row['amount'],'Level formula')

    def test_project_and_cache(self):
        o={'typ':'Reward','category':'Reward','path':'hunter/projects/test.juice'}
        self.assertEqual(loot.source_type(o),'Project')
        o.update(typ='BundleItem',path='hunter/sealed_cache.mitem')
        self.assertEqual(loot.source_type(o),'Cache')

    def test_standalone_report(self):
        value='</script><script>unexpected()</script>'
        with tempfile.TemporaryDirectory() as tmp,patch.object(loot,'packet',return_value={'labels':['A','B']}):
            result=loot.write(tmp,None,None,threading.Event(),value).read_text('utf8')
            self.assertNotIn(value,result)
            self.assertIn('Content-Security-Policy',result)
            self.assertIn('data:image/svg+xml;base64',result)
            encoded=re.search(r"atob\('([^']+)'\)",result)[1]
            self.assertEqual(json.loads(gzip.decompress(base64.b64decode(encoded)))['selected'],value)

    def test_cancel_keeps_previous_report(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(loot,'packet',return_value={}):
            stop=threading.Event()
            path=Path(tmp)/loot.FILE
            path.write_bytes(b'old')
            with self.assertRaises(engine.Cancelled):
                loot.write(tmp,None,None,stop,progress=lambda message:stop.set())
            self.assertEqual(path.read_bytes(),b'old')
            self.assertEqual(list(Path(tmp).iterdir()),[path])

if __name__=='__main__':unittest.main()
