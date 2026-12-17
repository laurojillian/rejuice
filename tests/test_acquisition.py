"""Portable examples for acquisition sources. No external website or game data needed."""
import unittest
import acquisition as ac

ID='0123456789ABCDEF0123456789ABCDEF'
TRACK='hunter/rewards/tieredrewardset_y9s1_seasonlevel.mtieredrewardset'
DECL=f'''TieredReward X < uid={ID} >
{{
 myReward ./grant.mreward
}}
'''
TIERS=f'''TieredRewardSet Track
{{
 myNormalTierRewards
 {{
  TieredRewardEntry "Level 67"
  {{
   myScore 8
   myNormalReward < uid={'0'*32} > = X {ID}
  }}
 }}
 myVIPTierRewards
 {{
  TieredRewardEntry "Prestige Bronze"
  {{
   myScore 1
   myNormalReward < uid={'0'*32} > = X {ID}
  }}
 }}
}}'''
REWARD='''RewardGroup Group
{
 myRewards
 {
  RewardItem Gear
  {
   myItemTypeFile "hunter/item/gear.mitem"
  }
  RewardItem BP
  {
   myItemTypeFile "hunter/item/recipe.mitem"
  }
 }
}'''


class Sources(unittest.TestCase):
    def test_uid_and_score(self):
        rewards=list(ac.tiers(TRACK,DECL+TIERS))
        self.assertEqual(len(rewards),2)
        self.assertEqual(rewards[0][0],'hunter/rewards/grant.mreward')
        self.assertEqual(rewards[0][1]['title'],'Y9S1 · Standard track · Level 8')
        self.assertEqual(rewards[1][1]['title'],'Y9S1 · Premium track · Level 1 · Prestige Bronze')
        self.assertEqual([e['line'] for e in rewards[0][1]['evidence']],[11,12,3])

    def test_unresolved_tier(self):
        for text in [DECL+DECL+TIERS,TIERS,DECL+TIERS.replace('myNormalReward','myAlternateReward'),
                     DECL+TIERS.replace('myScore','myOtherScore')]:
            self.assertEqual(list(ac.tiers(TRACK,text)),[])

    def test_no_inferred_grant(self):
        self.assertEqual([x[0] for x in ac.grants('grant.mreward',REWARD)],
                         ['hunter/item/gear.mitem','hunter/item/recipe.mitem'])
        self.assertEqual(list(ac.grants('grant.mreward',REWARD.replace('RewardItem','CostItem'))),[])
        self.assertEqual(list(ac.grants('grant.mreward','include "hunter/item/recipe.mitem"')),[])

    def test_eligible_tag(self):
        text='LootGroup Blueprints\n{\nmyIncludeLootTags\n{\nItemTag a Descent_Blueprint_Cache\n}\n}'
        self.assertEqual(ac.selector('cache',text)['line'],5)
        for t in (text.replace('Include','Exclude'),text.replace('Blueprints','Items'),
                  text.replace('ItemTag','ItemTag b AnotherTag\nItemTag')):
            self.assertIsNone(ac.selector('cache',t))
        self.assertIsNone(ac.item_tag(text,ac.TAG))

    def test_journey_requires_membership(self):
        route=dict(kind='journey')
        self.assertEqual(ac.verified([route],{}),[])
        self.assertEqual(ac.verified([route],{'set':{'uid':'other'}}),[])
        self.assertEqual(ac.verified([route],{'set':{'uid':ac.FIELD_GENERAL}}),[route])
        self.assertEqual(ac.short([]),'Unknown')

    def test_season_tag_is_not_a_route(self):
        text='CraftingBlueprintItem other\n{\nmyTags\n{\nItemTag a Y8S4_Blueprint\n}\n}'
        self.assertEqual(ac.item_tag(text,'Y8S4_Blueprint')[0],5)
        self.assertEqual(ac.verified([],{'set':{'uid':ac.FIELD_GENERAL}}),[])
        self.assertIsNone(ac.item_tag(text.replace('myTags','myExcludeTags'),'Y8S4_Blueprint'))


if __name__=='__main__':unittest.main()
