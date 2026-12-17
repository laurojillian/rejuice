"""Workspace compatibility and coverage checks for the Windows beta."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import tempfile
import library,engine

class Release(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def test_disconnect(self):
        config=self.root/'library.json'
        with patch.object(library,'PREF',config):
            self.assertEqual(library.active(),engine.DATA)
            data=self.root/'library'/'Data'
            engine.database(data).close()
            library.activate(data)
            self.assertEqual(library.active(),data)
            saved=config.read_bytes()
            data.rename(data.with_name('offline'))
            with self.assertRaises(ValueError):library.active()
            self.assertEqual(config.read_bytes(),saved)
            self.assertFalse(data.exists())
    def test_coverage(self):
        a,b=self.root/'A',self.root/'B'
        for d in (a,b):(d/'raw_files').mkdir(parents=True)
        self.assertEqual(library.coverage([a,b]),'')
        (a/'images').mkdir()
        (b/'sounds').mkdir()
        self.assertEqual(library.coverage([a,b]),'A only: images\nB only: sounds')
        self.assertEqual(library.coverage([a/'raw_files',b/'raw_files']),'')
    def test_legacy_html(self):
        legacy=self.root/'ECHO.html'
        legacy.touch()
        self.assertEqual(engine.report_path(self.root),legacy)
        fresh=self.root/'Rejuice.html'
        fresh.touch()
        self.assertEqual(engine.report_path(self.root),fresh)
