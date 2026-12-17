"""Verify .rejuice labels independently of the Windows locale."""
from pathlib import Path
import errno
import unittest
import engine, definitions, lookup, catalog, insights, analysis_window, reports
from decimal import Decimal
from inspector import fmt

class EnglishInterface(unittest.TestCase):
    def test_profiles_and_status(self):
        self.assertEqual(engine.PROFILES,('Schematics','Item folder','Game Files'))
        self.assertEqual(engine.STATES,('Unchanged','Changed','A only','B only','Unresolved'))
        self.assertEqual(lookup.SCOPES,('A and B','Search A only','Search B only'))
        self.assertEqual(lookup.MODES,('Path','Full text','Substring','Reference','SHA-256'))
        self.assertEqual(analysis_window.DETAILS,('Comparison','Details','References','Images','Watch'))
        self.assertEqual(analysis_window.MODES,('Balance','New','Key changes','Recurring flags','Presentation only','Watchlist','File groups'))
        self.assertEqual(definitions.CATEGORY['.mloottable'],'Loot table')

    def test_english_numbers(self):
        self.assertEqual(reports.number(Decimal('3.50')),'3.5')
        self.assertEqual(fmt(2260041),'2,260,041')
        self.assertEqual(analysis_window.val(dict(raw='0.13',percent=False)),'0.13')

    def test_windows_errors(self):
        self.assertEqual(engine.error_text(OSError(errno.EACCES,'localized system text')),'Access denied (error 13)')
        self.assertIn('Insufficient disk space',engine.error_text(OSError(errno.ENOSPC,'localized system text')))
        self.assertIn('extracted raw_files',catalog.ARCHIVE_NOTICE)

    def test_entry_points(self):
        self.assertEqual(engine.DATA.name,'Data')
        self.assertEqual(insights.NAME,'Analysis-0.3.1.sqlite3')
        for script,flag in [('Rejuice-Search.cmd','--search'),('Rejuice-Analysis.cmd','--analysis'),('Start-Rejuice.cmd','desktop.py')]:
            data=(engine.APP/script).read_text('utf8')
            self.assertIn(flag,data)
            self.assertIn('Python with Tk was not found',data)
        self.assertIn('lang="en"',(engine.APP/'report.html').read_text('utf8'))
        self.assertIn("toLocaleString('en-US')",(engine.APP/'report.js').read_text('utf8'))

if __name__=='__main__':unittest.main()
