"""Portable structural comparison fixtures."""
import sqlite3,unittest
from unittest.mock import patch
import keychanges as kc

class FieldTests(unittest.TestCase):
    def test_duplicate_brand(self):
        x='ItemTag "New ItemTag (8)" Brand_U\nItemTag "New ItemTag (9)" Brand_U'
        change,=kc.compare(x,x.replace('(9)" Brand_U','(9)" Named_Brand_U'))
        self.assertEqual((change['a']['line'],change['a']['value'],change['b']['value']),(2,'Brand_U','Named_Brand_U'))

    def test_renamed_header(self):
        text='Event "Winter" < uid='+'A'*32+' >\n{\n myStart 123\n}'
        c,=kc.compare(text,text.replace('Winter','Christmas'))
        self.assertEqual((c['field'],c['op'],c['b']['value']),('Event','Changed','Christmas'))

    def test_repeated_scope(self):
        text='Item\n{\n myFlag TRUE\n}\nItem\n{\n myFlag FALSE\n}'
        changes=kc.compare(text,text.replace('TRUE','FALSE'))
        self.assertCountEqual([c['op'] for c in changes],['Added','Removed'])

    def test_distinct_scopes(self):
        text='Item "First"\n{\n myCost 4\n}\nItem "Second"\n{\n myCost 5\n}'
        changes=kc.compare(text,text.replace('First','Third').replace('4','6'))
        self.assertFalse(any(c['op']=='Changed' for c in changes))

    def test_empty_vs_absent(self):
        c,=kc.compare('myIcon ""','')
        self.assertEqual(kc.display(c,'a'),('(empty)','Line 1'))
        self.assertEqual(kc.display(c,'b'),('Not specified',''))

    def test_id_only(self):
        a,b=['myReference "Same" '+v*32 for v in 'AF']
        c,=kc.compare(a,b)
        self.assertEqual([c[s]['value'] for s in 'ab'],[a,b])

    def test_order_and_whitespace(self):
        self.assertEqual(kc.compare('myCost 1','  myCost 1\n'),[])
        c,=kc.compare('myCost 1\nmyFlag TRUE','myFlag TRUE\nmyCost 1')
        self.assertEqual(c['op'],'Reordered')

    def test_inheritance(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table a(path text,doc integer)')
        db.execute('insert into a values(?,1)',(kc.SCHEMA,))
        schema='class Item < uid=auto >\n{\n bool myIsDestroyableFlag TRUE\n}\nclass PrototypeLayout : Item\n{\n}\n'
        text='PrototypeLayout "X" < uid=auto >'
        def origin(t):
            return kc.destroy_default(db,'a',dict(typ='PrototypeLayout',roots=1),t)
        with patch('keychanges.direct',return_value=schema):
            result=origin(text)
            self.assertEqual((result['line'],result['inheritanceLine'],result['value']),(3,5,'TRUE'))
            self.assertIsNone(origin(text+' : Parent'))
            self.assertIsNone(origin(text+'\n{\n myIsDestroyableFlag FALSE\n}'))
        with patch('keychanges.direct',return_value=schema.replace(': Item\n{',': Item\n{\n bool myIsDestroyableFlag FALSE')):
            self.assertIsNone(origin(text))
        db.execute('delete from a')
        self.assertIsNone(origin(text))

if __name__=='__main__':unittest.main()
