"""Synthetic .rjuice compatibility, integrity, privacy and cross-edition tests."""
from contextlib import closing
import hashlib
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import zlib

import engine
import insights
import snapshots as s
from snapshot_search import Search, scopes


class Portable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        cls.data = cls.base/'Receiver'
        roots = [cls.base/x/'raw_files' for x in ('PrivateA', 'PrivateB')]
        for i, root in enumerate(roots):
            root.mkdir(parents=True)
            (root/'demo.mtalent').write_text('Talent Demo <uid='+'A'*32+'>\n{\n'
                'myReward '+'B'*32+'\nmyPercentageDamage '+('0.13', '0.85')[i]+
                f'\nmyMaxStacks {30-i*10}\nmyRepeated 1\nmyRepeated 2\n}}')
            (root/'linked.mreward').write_text('Reward Sample <uid='+'B'*32+'>\n{\nmyCount 5\n}')
            (root/'secret.key').write_text('NEVER EXPORT SECRET MATERIAL')
            (root/'image.bin').write_bytes(b'\0'*20+b'NO MEDIA')
            (root/('old.txt', 'new.txt')[i]).write_text('Plain text outside definitions.')
            (root/'match.txt').write_text('Plain text outside definitions.')
        cls.folder = engine.run(roots, ['Alpha', 'Beta'], 'Game Files', data=cls.base/'Data')['directory']
        insights.build_base(cls.folder)
        for root in roots:
            root.rename(root.parent/'offline')
        cls.exports = {}
        cls.items = {}
        for tier in s.TIERS:
            for side in 'ab':
                key = (tier, side)
                path = cls.base/f'{tier}-{side}.rjuice'
                source = s.export(cls.folder, side, tier, path)
                cls.exports[key] = path
                result = s.install(path, cls.data)
                assert result == source
                cls.items[key] = result

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pair(self, tier, other=None):
        return self.items[tier, 'a'], self.items[other or tier, 'b']

    def test_round_trip(self):
        self.assertEqual(len(s.library(self.data)), 8)
        for i, tier in enumerate(s.TIERS):
            a, b = self.pair(tier)
            self.assertEqual(a['label'], 'Alpha')
            self.assertEqual(b['label'], 'Beta')
            self.assertEqual(a['indexed'], 6)
            self.assertEqual(a['counts'].get('files'), 6 if i else None)
            self.assertEqual(a['counts'].get('texts'), [None, None, 2, 3][i])
            with closing(Search(self.data, a, b)) as q:
                count, rows = q.find('Definitions', 'demo', 'Changed')
                self.assertEqual(count, 1)
                path = rows[0]['path']
                title, blocks, _ = q.detail(path)
                self.assertIn('+72 PP', title)
                self.assertIn('-10', title)
                self.assertNotIn('myRepeated', blocks[0])
                self.assertIn('myReward', q.detail(path, 'Links')[1][0])
                self.assertIn('demo.mtalent', q.detail('linked.mreward', 'Links')[1][0])
                self.assertEqual(q.find('Loot & rewards', 'Sample')[0], 1)
                if i:
                    self.assertEqual(q.find('Files', '', 'Differences')[0], 3)
                    self.assertEqual(q.find('Files', 'new.txt', 'B only')[0], 1)
                if i >= 2:
                    self.assertEqual(q.find('Indexed text', 'myMaxStacks')[0], 1)
                    self.assertIn('myMaxStacks 20', q.detail(path, 'Source')[1][1])
                    self.assertEqual(q.find('Indexed text', 'outside definitions')[0], 3 if i == 3 else 0)

    def test_coverage(self):
        for tier in s.TIERS:
            a, b = self.pair('Community', tier)
            self.assertEqual(scopes(a, b), ['Definitions', 'Loot & rewards'])
            with closing(Search(self.data, a, b)) as q:
                with self.assertRaises(ValueError):
                    q.find('Files')
                self.assertEqual(q.find('Definitions', '', 'Changed')[0], 1)
        with closing(Search(self.data, *self.pair('Research', 'Full Text'))) as q:
            self.assertEqual(q.find('Indexed text', 'outside definitions')[0], 0)

    def test_no_private_sources_or_opposite_build(self):
        for tier in s.TIERS:
            path = self.exports[tier, 'a']
            with path.open('rb') as src:
                s.read_header(src)
                while True:
                    kind, n = s.FRAME.unpack(src.read(s.FRAME.size))
                    body = src.read(n)
                    if kind == b'Z':
                        break
                    content = s.inflate(body[s.PART.size:]).encode() if kind == b'D' else s.unpack(body)
                    for token in (b'PrivateA', b'PrivateB', b'Beta', b'new.txt', b'NEVER EXPORT',
                                  b'NO MEDIA', b'myMaxStacks 20', str(self.base).encode()):
                        self.assertNotIn(token, content)
        with self.assertRaises(ValueError):
            s.export(self.folder, 'a', 'Community', self.base/'invalid.rjuice', str(self.base))

    def test_corruption_and_truncation(self):
        raw = self.exports['Full Text', 'a'].read_bytes()
        path = self.base/'damaged.rjuice'
        for data in (b'', raw[:-5], b'INVALID'+raw[7:], raw+b'x', raw[:-1]+bytes([raw[-1]^1]),
                     raw.replace(b'Alpha', b'Omega', 1), raw[:8]+s.FRAME.pack(b'H', 2**32-1)):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                s.install(path, self.data)
        self.assertEqual(len(s.library(self.data)), 8)
        self.assertFalse(list(s.library_path(self.data).glob('.import-*')))

    def test_unsafe_inventory_even_with_matching_hash(self):
        path = self.base/'malformed.rjuice'
        raw = self.exports['Standard', 'a']
        data = bytearray()
        with raw.open('rb') as src:
            s.read_header(src)
            end = src.tell()
            src.seek(0)
            data.extend(src.read(end))
            while True:
                tag, n = s.FRAME.unpack(src.read(s.FRAME.size))
                block = src.read(n)
                if tag == b'F':
                    block = s.zstd.compress(s.unpack(block).replace(b'old.txt', b'../old.txt'))
                data.extend(s.FRAME.pack(tag, len(block))+block)
                if tag == b'Z':
                    break
        path.write_bytes(data+hashlib.sha256(data).digest())
        with self.assertRaisesRegex(ValueError, 'Unsafe'):
            s.install(path, self.data)
        for item in ('//server/path', 'Z:/file', 'a\\b', 'a/../secret', '/start', 'a//b'):
            with self.assertRaises(ValueError):
                s.relative(item)

    def test_duplicate_and_remove(self):
        data = self.base/'Separate'
        path = self.exports['Community', 'a']
        item = s.install(path, data)
        self.assertEqual(item, s.install(path, data))
        self.assertEqual(s.library(data), [item])
        s.remove(data, item['digest'])
        self.assertEqual(s.library(data), [])
        self.assertTrue(path.is_file())
        with self.assertRaises(FileExistsError):
            s.export(self.folder, 'a', 'Community', path)
        with self.assertRaises(ValueError):
            s.install(path, data, confirmed=s.preview(self.exports['Standard', 'a']))

    def test_cancel_and_disk_limit(self):
        stop = threading.Event()
        target = self.base/'cancel.rjuice'
        with self.assertRaises(engine.Cancelled):
            s.export(self.folder, 'b', 'Standard', target, stop=stop, progress=lambda _: stop.set())
        self.assertFalse(target.exists())
        stop.clear()
        source = self.exports['Full Text', 'b']
        with self.assertRaises(engine.Cancelled):
            s.install(source, self.data, stop, lambda _: stop.set())
        with patch('snapshots.shutil.disk_usage') as space:
            space.return_value.free = 1024
            with self.assertRaisesRegex(ValueError, 'space'):
                s.install(source, self.data)
        self.assertEqual(len(s.library(self.data)), 8)

    def test_large_sections_and_limits(self):
        folder = self.base/'Segments'
        roots = [folder/x/'raw_files' for x in ('One', 'Two')]
        for root in roots:
            root.mkdir(parents=True)
            (root/'huge.txt').write_bytes(b'0123456789abcdef'*2100000+b'\nLAST SECTION\n')
        run = engine.run(roots, ['One', 'Two'], 'Game Files', data=folder/'Data')['directory']
        path = folder/'one.rjuice'
        meta = s.export(run, 'a', 'Full Text', path)
        self.assertGreater(meta['counts']['texts'], 1)
        item = s.install(path, folder/'Library')
        with closing(Search(folder/'Library', item)) as q:
            self.assertEqual(q.find('Indexed text', 'LAST SECTION')[0], 1)
            part = meta['counts']['texts']-1
            self.assertIn('LAST SECTION', q.detail('huge.txt', 'Source')[1][0])
            self.assertIn(f'Section {part+1} of', q.detail('huge.txt', 'Source', part)[1][0])
            self.assertIn('Section 1 of', q.detail('huge.txt', 'Source', 0)[1][0])
        with patch.object(s, 'MAX_TEXT', 50):
            with self.assertRaises(ValueError):
                s.inflate(zlib.compress(b'A'*51))
        with self.assertRaises(ValueError):
            s.unpack(s.zstd.compress(b'A')+b'trailing')
