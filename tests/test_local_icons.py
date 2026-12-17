"""Synthetic exports with different images at the same relative path."""
import base64
from contextlib import closing
import io
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from PIL import Image
import balance
import engine
import insights
import lookup
import previews
import studio
from test_rejuice import layout

SHEET = 'hunter/ui/icons.spritesheet'
TILE = 'test_tile'
NUMBER = previews.sprite_id(TILE)
SPRITE = f'myIconSprite "mySpriteId = {NUMBER}, mySpritesheet = F\\"{SHEET}\\""'
BLOCK = '{ myName = "test_tile", myX = 0.5, myY = 0, myW = 0.5, myH = 1 }'


def make_pair(base):
    roots = [base / name / 'raw_files' for name in ('Alpha', 'Beta')]
    for index, root in enumerate(roots):
        items = root / engine.SUB
        items.mkdir(parents=True)
        for i in [1, 2]:
            value = '0.2' if index and i == 1 else '0.1'
            flags = 'myIcon ""\n' + SPRITE
            (items / f'prototype_layout_{i}.mitem').write_text(
                layout(value, uid=str(i)*32, name=f'Demo {i}', flags=flags), 'utf8')
        meta = root / (SHEET + '.decompiled')
        meta.parent.mkdir(parents=True)
        meta.write_text('myTexture = "hunter/ui/symbols.dds"\n' + BLOCK, 'utf8')
        folder = root.parent / 'images/ui'
        folder.mkdir(parents=True)
        image = Image.new('RGB', (32, 16), 'black')
        image.paste('green', (0, 0, 16, 16))
        image.paste('red', (16, 0, 24 + 4*index, 16))
        image.save(folder / 'symbols.png')
    return roots


def extract(base, roots, profile='Schematics'):
    run = engine.run(roots, ['Alpha', 'Beta'], profile, data=base/'Data')
    return run['directory']/'Rejuice.html'


def content(path):
    html = path.read_text('utf8')
    return json.JSONDecoder().raw_decode(html.split('const data=', 1)[1])[0]


def pixels(bank, key):
    return Image.open(io.BytesIO(base64.b64decode(bank[key].split(',')[1])))


class LocalIcons(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.roots = make_pair(self.base)
        self.a, self.b = self.roots
        self.pic = self.b.parent/'images/ui/symbols.png'
        self.meta = self.b/(SHEET+'.decompiled')
        self.obj = dict(sprite=[NUMBER, SHEET], icon='', category='Schematic')

    def test_self_contained_distinct_sides_and_deduplication(self):
        with patch.object(previews, 'read_picture', wraps=previews.read_picture) as read:
            report = extract(self.base, self.roots)
            self.assertEqual(read.call_count, 2)
        self.pic.unlink()
        data = content(report)
        self.assertNotIn(str(self.base), report.read_text('utf8'))
        self.assertEqual(len(data['icons']), 2)
        for row in data['rows']:
            self.assertFalse(row['sprite'])
            for side, width in [('a', 8), ('b', 12)]:
                im = pixels(data['icons'], row[side]['art'])
                self.assertEqual(im.size, (16, 16))
                self.assertEqual(im.getbbox(), (0, 0, width, 16))
                self.assertEqual(im.getpixel((1, 1)), (255, 255, 255, 255))
                self.assertEqual(im.getpixel((15, 1))[3], 0)

    def test_new_run_refreshes_changed_pixels(self):
        before = content(extract(self.base, self.roots))
        self.pic.write_bytes((self.a.parent/'images/ui/symbols.png').read_bytes())
        after = content(extract(self.base, self.roots, 'Item folder'))
        self.assertEqual(len(before['icons']), 2)
        self.assertEqual(len(after['icons']), 1)

    def test_missing_side_never_borrows_icon(self):
        self.pic.unlink()
        row = content(extract(self.base, self.roots))['rows'][0]
        self.assertTrue(row['a']['art'])
        self.assertFalse(row['b']['art'])
        report = balance.Report(None, None, self.roots, quick=True)
        self.assertFalse(report.icon({'a': self.obj, 'b': self.obj}))
        self.assertTrue(report.icon({'a': self.obj, 'b': None}))

    def test_invalid_or_ambiguous_sheet(self):
        for entry in [BLOCK+BLOCK, BLOCK.replace('0.5', '2'), BLOCK.replace(TILE, 'other'),
                      BLOCK.replace('0.5', '1e500'), BLOCK.replace('0.5', '0')]:
            self.meta.write_text('myTexture = "hunter/ui/symbols.dds"\n'+entry, 'utf8')
            self.assertIsNone(previews.preview(None, self.b, 'b', self.obj)[0])
        self.meta.write_bytes(b'\xff')
        self.assertIsNone(previews.preview(None, self.b, 'b', self.obj)[0])

    def test_direct_color_art_and_corrupt_fallback(self):
        obj = dict(self.obj, icon='hunter/ui/direct.dds')
        target = self.pic.with_name('direct.png')
        Image.new('RGBA', (7, 5), (21, 54, 75, 110)).save(target)
        self.assertEqual(previews.preview(None, self.b, 'b', obj)[0].getpixel((0, 0)), (21, 54, 75, 110))
        target.write_bytes(b'invalid')
        self.assertEqual(previews.preview(None, self.b, 'b', obj)[0].size, (16, 16))

    def test_raw_dds_and_unsafe_references(self):
        target = self.b/'hunter/ui/raw.dds'
        Image.new('RGB', (12, 8), 'yellow').save(target)
        obj = dict(icon='hunter/ui/raw.dds')
        self.assertEqual(previews.preview(None, self.b, 'b', obj)[0].size, (12, 8))
        for bad in ['../raw.dds', '.. /raw.dds', 'C:/raw.dds', '//share/raw.dds', 'bad\x00.dds']:
            with self.assertRaises(ValueError):
                previews.clean(bad)
            self.assertIsNone(previews.preview(None, self.b, 'b', dict(icon=bad))[0])
        self.assertIsNone(previews.preview(None, self.b, 'b', dict(sprite=[NUMBER, '../escape.spritesheet']))[0])

    def test_studio_and_index_integrity(self):
        stop = Event()
        run = engine.run([p.parent for p in self.roots], ['A','B'], 'Game Files', data=self.base/'Data')
        folder = run['directory']
        insights.build(folder)
        with closing(insights.open_cache(folder)) as db, lookup.connection(folder/'Index.sqlite3', stop) as raw:
            packet = studio.collect(folder, db, raw, stop)
            current = next(e for e in packet['entries'] if e['name']=='Demo 1')
            unchanged = next(row[-1] for row in packet['extra'] if row[1]=='Demo 2')
            self.assertEqual(current['icon'], unchanged['icon'])
            self.assertEqual(pixels(packet['icons'], current['icon']).getbbox(), (0, 0, 12, 16))
            self.pic.write_bytes((self.a.parent/'images/ui/symbols.png').read_bytes())
            self.assertIsNone(previews.preview(raw, self.b.parent, 'b', self.obj)[0])


if __name__ == '__main__':
    unittest.main()
