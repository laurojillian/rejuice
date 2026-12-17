"""Synthetic tests for player-facing claims. No comparison folder needed."""
import unittest
from unittest.mock import patch
import player_impact as pi

RULE="""LootItemList LootItemList_Brand_X
{
 LootItem Named
 {
  myConditions
  {
   myConditionList
   {
    LootConditionIsInDarkZone IsNOTinDZ
    {
     myIsNegated TRUE
    }
   }
  }
  myIncludeLootTags
  {
   LootTagsAND "Group"
   {
    ItemTag one Named_Item
    ItemTag two Named_Brand_X
   }
  }
 }
}
LootGroup Trial
{
 myLootItemList = LootItemList_Brand_X 00000000000000000000000000000000
}
"""
OLD='ArmorItem Test\n{\n myTags\n {\n ItemTag one Named_Item\n ItemTag two Brand_X\n ItemTag three Brand_X\n }\n}'
NEW=OLD.replace('three Brand_X','three Named_Brand_X')


class ImpactTests(unittest.TestCase):
    def lookup(self,old=OLD,new=NEW,a=RULE,b=RULE):
        with patch.object(pi,'read',side_effect=lambda raw,s,path:(path,a if s=='a' else b)):
            return pi.named_filter(None,old,new,'Brand_X','Test Brand')

    def test_match(self):
        result=self.lookup()
        self.assertIn('Test Brand targeted loot',result['text'])
        self.assertNotIn('season reward',result['text'])
        self.assertEqual(len(result['sources']),8)

    def test_no_previous_rule(self):
        self.assertIsNone(self.lookup(a=''))

    def test_other_conditions(self):
        for other in (RULE.replace('TRUE','FALSE'), RULE.replace('Named_Item','Named_Item_DZ'),
                      RULE.replace('LootTagsAND','LootTagsOR'), RULE.replace('ItemTag two','ItemTag third Extra\nItemTag two')):
            self.assertIsNone(self.lookup(b=other))

    def test_tag_was_already_present(self):
        self.assertIsNone(self.lookup(old=NEW))

    def test_missing_companion_tag(self):
        self.assertIsNone(self.lookup(new=NEW.replace('Named_Item','Named_Gear')))

    def test_season_reference(self):
        uid='A'*32
        path=pi.LOOT+'test.mloottable'
        reward='include "'+path+'"\nRewardGroup test\n{\nmyRewards\n{\nRewardLoot slot\n{\nmyLootTable < uid=X > = Test '+uid+'\nmyMinLevel 40\n}\n}\n}'
        table='LootTable Test < uid='+uid+' >\n{\nmyIncludeLootTags\n{\nLootTagsAND x\n{\nItemTag a Named_Brand_X\nItemTag b Y8S4_Named_Gear_02\n}\n}\n}'
        tags={'Y8S4_Named_Gear_02','Named_Brand_X'}
        def run(data):
            def fake(raw,side,file):return file,data if file==path else reward
            entry=(pi.REWARDS+'test.mreward',dict(title='Level 32',evidence=[]))
            with patch.object(pi,'read',side_effect=fake),patch.object(pi,'tiers',return_value=[entry]):
                return pi.season_filter(None,tags,'Named_Brand_X')
        self.assertIn('minimum player level 40',run(table)[0])
        self.assertIsNone(run(table.replace(uid,'B'*32)))
        self.assertIsNone(run(table.replace('Gear_02','Gear_03')))

    def test_destruction_unknown_before(self):
        change=dict(field='myIsDestroyableFlag',a=None,b=dict(value='False'))
        result=pi.structural(None,{'b':{'category':'Schematic'}},'','',[change])
        self.assertNotIn('no longer',result['text'])

    def test_unknown(self):
        result=pi.structural(None,{},'','',[])
        self.assertEqual(result['basis'],'Unclear')

if __name__=='__main__':unittest.main()
