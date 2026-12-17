"""Portable page export and comparison formatting tests."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import balance,page_export


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_redirected_downloads(self):
        folder=self.root/'Redirected Downloads'
        choose=Mock(side_effect=AssertionError('unexpected save dialog'))
        with patch('page_export.downloads',return_value=folder):
            one=page_export.save('{"name":"Drífa"}',2,choose)
            two=page_export.save('{}',2,choose)
        self.assertNotEqual(one,two)
        self.assertEqual(one.parent,folder)
        self.assertTrue(one.name.startswith('Analysis-Page-2-'))
        self.assertEqual(one.read_text('utf8'),'{"name":"Drífa"}')
        self.assertEqual(two.read_text('utf8'),'{}')

    def test_cancel_unavailable_downloads(self):
        with patch('page_export.downloads',side_effect=OSError()):
            self.assertIsNone(page_export.save('{}',1,lambda n:''))
        self.assertEqual(list(self.root.iterdir()),[])

    def test_fallback_and_collision(self):
        dest=self.root/'chosen.json'
        with patch('page_export.downloads',return_value=self.root),patch('page_export.uuid.uuid4') as uid:
            uid.return_value.hex='a'*32
            original=page_export.save('first',3,lambda n:None)
            chosen=page_export.save('second',3,lambda n:dest)
        self.assertEqual(original.read_text('utf8'),'first')
        self.assertEqual(chosen.read_text('utf8'),'second')
        self.assertEqual(chosen,dest)

    def test_write_failure(self):
        with patch('page_export.downloads',side_effect=OSError()):
            with self.assertRaises(OSError):
                page_export.save('{}',1,lambda n:self.root/'missing'/'file.json')


class BalanceLabels(unittest.TestCase):
    def change(self,attr,a,b):
        def side(value):
            return dict(attr=attr,key='myValue',raw=value,channel='Base',percent=False,label='internal',line=1)
        return dict(a=side(a),b=side(b),field='myValue',delta=balance.definitions.delta(side(a),side(b)))

    def test_damage_context(self):
        change=self.change(balance.MARK_DAMAGE,'0.60','0.65')
        self.assertEqual(balance.display_change(change,balance.CROWD_CONTROL),
                         ('Damage transferred','60%','65%','+5 PP'))
        self.assertEqual(balance.display_change(change,balance.CRITICAL_MEASURES)[0],'Backpack modifier')
        self.assertEqual(change['delta'],'+0.05')
        self.assertEqual(change['a']['raw'],'0.60')

    def test_distance_context(self):
        change=self.change(balance.DISORIENT,'5.0','10.0')
        self.assertEqual(balance.display_change(change,balance.APEX_PREDATOR),
                         ('Disorient radius','5 m','10 m','+5 m'))
        self.assertEqual(balance.display_change(change,balance.OVERWHELMING)[0],'Extra radius')


if __name__=='__main__':unittest.main()
