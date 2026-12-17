"""Synthetic tests for the offline reward reader."""
import sqlite3,unittest
from unittest.mock import patch
import reward_intel as ri


class TestRewards(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('create table locations(side integer,path text,uid text,k text)')
        self.db.execute('create table b(path text,doc integer)')
        self.reader=ri.Reader(self.db,self.db)
        self.docs={}
        self.items={}
        for p in (patch('lookup.direct',side_effect=lambda db,k:self.docs[k]),
                  patch('insights.item',side_effect=lambda db,k:self.items[k])):
            p.start()
            self.addCleanup(p.stop)

    def obj(self,name,path,body,kind='NPC',uid=None,side=1):
        n=len(self.docs)+1
        self.docs[n]=body
        obj=dict(name=name,path=path,internal=name,doc=n,category=kind,uid=uid or f'{n:032X}')
        self.db.execute('insert into locations values(?,?,?,?)',(side,path,obj['uid'],str(n)))
        self.items[str(n)]={'ab'[side]:obj}
        return obj

    def test_uid_side_and_ambiguity(self):
        a=self.obj('same','a','',side=0)
        ref='myLootTable < uid='+'F'*32+' > = target '+a['uid']
        self.assertIsNone(self.reader.by_ref(ref))
        b=self.obj('right','b','',uid=a['uid'])
        self.assertEqual(self.reader.by_ref(ref),b)
        self.obj('wrong','c','',uid=a['uid'])
        self.assertIsNone(self.reader.by_ref(ref))

    def test_weight_is_not_group_chance(self):
        rows=enumerate(['LootGroup Prize','{','LootItem One','{','myDropWeight 100.0',
                        'myDropChancePercentage 10.0','}','}','LootGroup Other','{','myDropChancePercentage 3.0','}'],1)
        result=ri.groups(rows)
        self.assertEqual([x['chance'] for x in result],[None,'3.0'])
        self.assertEqual(ri.summarize(result),'Prize · Other (3% group chance)')

    def test_inheritance_and_override(self):
        zone=self.obj('Place','z','')
        self.obj('base','base.mbounty','myDifficulty Hard\nmyNamedZone = zone '+zone['uid'],'Bounty')
        child=self.obj('child','child.mbounty','include "base.mbounty"\nBounty child < uid='+'F'*32+
                       ' > : base\nmyDifficulty Heroic','Bounty')
        result=self.reader.read(child)
        self.assertEqual(result['difficulty'],'Heroic')
        self.assertEqual(dict(result['summary'])['District'],'Place')
        self.assertEqual(result['announcement'],'')
        self.assertTrue(any(e['path']=='base.mbounty' and e['line']==2 for e in result['sources']))

    def test_default_and_follow(self):
        self.docs[99]='MissionDifficulty myDifficulty Normal'
        self.db.execute("insert into b values('hunter/game system data/fruit/bounty/bounty.fruit',99)")
        self.obj('Next','next.mbounty','','Bounty')
        ref=self.obj('bonus','bonus.mreward','myBounty "next.mbounty"\nmyStartsAutomatically TRUE')
        group=self.obj('rewards','list.mreward','RewardBounty New = bonus '+ref['uid'])
        mission=self.obj('test','start.mbounty','myReward = group '+group['uid'],'Bounty')
        r=self.reader.read(mission)
        self.assertEqual(r['difficulty'],'Normal')
        self.assertEqual(r['nextPath'],'next.mbounty')
        self.assertIn(['Completion','Auto-starts Next'],r['summary'])

    def test_cycle_and_missing(self):
        a=self.obj('one','one.mnpc','include "two.mnpc"\nNPC one < uid='+'1'*32+' > : two')
        self.obj('two','two.mnpc','include "one.mnpc"\nNPC two < uid='+'2'*32+' > : one\nmyLootTable = missing '+'3'*32)
        self.assertEqual(len(list(self.reader.hierarchy(a))),2)
        r=self.reader.read(a)
        self.assertFalse(r['tables'])
        self.assertTrue(r['notice'])

    def test_docs_separate_from_local_drop(self):
        o=self.obj(ri.UNLEASHED,'boss.mnpc','')
        r=self.reader.read(o)
        self.assertFalse(r['tables'])
        self.assertIn('Civic Center',r['announcement'])
        self.assertFalse(r['summary'])


if __name__=='__main__':unittest.main()
