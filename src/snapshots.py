"""Portable single-build snapshots. Only typed records cross the trust boundary."""
from collections import Counter, defaultdict
from compression import zstd
from contextlib import closing
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
import zlib

import catalog
import definitions
import engine
import insights
import lookup
import loot

TIERS = ('Community', 'Standard', 'Research', 'Full Text')
DESCRIPTIONS = (
    'Definitions, stats, dependency links, loot and blueprints. No file inventory or source documents.',
    'Community plus every indexed relative path, file size, type and available SHA-256.',
    'Standard plus technical references, timestamps and indexed text for analyzed definitions.',
    'Research plus all remaining indexed text, including large documents. Can take several GB.',
)
MAGIC = b'RJUICE\x00\x01'
FRAME = struct.Struct('<cI')
FILE = struct.Struct('<Q1s32s')
STAMP = struct.Struct('<q')
PART = struct.Struct('<32sIB')
BLOCK = 2 ** 20
MAX = 32 * BLOCK
MAX_TEXT = 48 * BLOCK  # A 32 MiB UTF-16 input can expand when converted to UTF-8.
TABLES = {'O': 'objects', 'E': 'edges', 'R': 'rewards', 'F': 'files', 'D': 'texts'}
NUMERIC = {'Attribute', 'AttributeListContainer', 'Blueprint', 'Brand Set', 'Gear Set',
           'Gear set brand', 'Exotic', 'Item', 'Item configuration', 'Named Item', 'Weapon',
           'Schematic', 'Talent', 'Talent rule', 'TalentListContainer', 'Modifier', 'Skill',
           'Skill tier', 'RecoilProfile', 'StatusEffect', 'PreattachedModDefinition',
           'BOOSkillMod', 'BOOSkillSet'}
SCHEMA = """
pragma journal_mode=off;
pragma synchronous=off;
pragma temp_store=file;
pragma cache_size=-64000;
create table info(meta text);
create table objects(path text primary key,name text,category text,uid text,digest blob,
                     stats text,technical text) without rowid;
create table edges(path text,kind text,target text,line integer);
create table rewards(id integer primary key,path text,name text,category text,details text);
create table reward_index(path text primary key,name text,category text,uid text,digest blob) without rowid;
create table files(path text primary key,size integer,kind text,digest blob,stamp integer) without rowid;
create table texts(digest blob,seq integer,body blob,unique(digest,seq));
"""
LOCAL = re.compile(r'(?:\b[A-Za-z]:[\\/]|^\\\\|^//|^/(?:Users|home)/)', re.I)


def require(ok, message='Invalid snapshot record.'):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def relative(path):
    require(isinstance(path, str) and 0 < len(path) <= 32768 and
            not any(c in path for c in ('\\', ':', '\0', '\n', '\r')) and
            not {'', '.', '..'}.intersection(path.split('/')), 'Unsafe relative path.')
    return path


def header(meta):
    require(isinstance(meta, dict) and set(meta) == {'label', 'tier', 'parser', 'indexed'}
            and meta['tier'] in TIERS and isinstance(meta['label'], str)
            and meta['label'].isprintable() and 0 < len(meta['label'].strip()) <= 100
            and not re.search(r'[\\/]', meta['label']) and isinstance(meta['parser'], str)
            and re.fullmatch(r'[\w.-]{1,60}', meta['parser']) and type(meta['indexed']) is int
            and 0 <= meta['indexed'] <= 50_000_000, 'Invalid edition, build label or index metadata.')
    return meta


def trim(data):
    if isinstance(data, dict):
        return {k: trim(v) for k, v in data.items()
                if k not in ('proof', 'evidence', 'snippet', 'raw', 'fields', 'doc', 'sha')}
    if isinstance(data, (tuple, list)):
        return [trim(v) for v in data]
    if isinstance(data, str) and LOCAL.search(data):
        return '[local reference omitted]'
    return data


def objects(db, raw, side, level, docs, stop):
    for (payload,) in db.execute('select payload from objects order by rowid'):
        engine.check(stop)
        o = json.loads(payload)[side]
        if not o:
            continue
        technical = {}
        if level >= 2:
            technical = trim({k: o.get(k) for k in ('internal', 'typ', 'quality', 'sprite', 'icon', 'roots', 'duplicate')})
            if o['doc']:
                docs.add(o['doc'])
        stats = {}
        if o['category'] in NUMERIC and o['roots'] <= 1:
            parsed, unsafe = definitions.values(lookup.direct(raw, o['doc']) or '')
            stats = {k: [v['raw'], v['percent'], v['line']] for k, v in parsed.items()
                     if k not in unsafe and not LOCAL.search(k)}
        yield encode([relative(o['path']), *trim([o['name'], o['category'], o['uid']]), o['sha'], stats, technical]) + b'\n'


def edges(db, side, stop):
    for path, kind, target, line in db.execute(
            'select source,kind,target,line from edges where side=? order by rowid', ('ab'.index(side),)):
        engine.check(stop)
        if not LOCAL.search(target):
            yield encode([relative(path), kind, target, line]) + b'\n'


def rewards(db, raw, side, stop, progress):
    graph = loot.graph(db, raw, side, stop, progress)
    nodes = graph['nodes']
    links = defaultdict(list)
    for src, line, kind, target, note in graph['links']:
        dest = nodes[target]
        links[src].append([kind, dest['name'], dest['path'], line, note])
    for key, node in nodes.items():
        engine.check(stop)
        data = dict(attributes=trim(node), links=links.get(key, []))
        if key in graph['tables']:
            data['table'] = graph['tables'][key]
        if node['cat'] == 'Blueprint':
            row = db.execute('select payload from blueprint_info where k=?', (key,)).fetchone()
            if row:
                data['blueprint'] = json.loads(row[0]).get(side)
        yield encode([relative(node['path']), *trim([node['name'], node['cat'], data])]) + b'\n'


def files(raw, side, level, stop):
    for path, size, kind, digest, stamp in raw.execute(
            f'select path,size,kind,sha,stamp from {side} order by path'):
        engine.check(stop)
        tail = STAMP.pack(stamp or 0) if level >= 2 else b''
        yield relative(path).encode() + b'\0' + FILE.pack(size, kind.encode(), digest or bytes(32)) + tail


def texts(raw, side, level, docs, stop):
    if level == 2:
        ids = 'select value from json_each(?)'
        params = (json.dumps(sorted(docs)),)
    else:
        ids = f'select doc from {side} where doc is not null'
        params = ()
    query = f'select id,digest,body from docs where id in ({ids}) order by id'
    for doc, digest, body in raw.execute(query, params):
        engine.check(stop)
        if body:
            yield PART.pack(digest, 0, 1) + body
        else:
            blocks = raw.execute('select seq,body from sections where doc=? order by seq', (doc,))
            previous = next(blocks)
            for current in blocks:
                engine.check(stop)
                yield PART.pack(digest, previous[0], 0) + previous[1]
                previous = current
            yield PART.pack(digest, previous[0], 1) + previous[1]


def publish(temp, target):
    # Both names are on the same volume. Never replace an existing file.
    if os.name == 'nt':
        os.rename(temp, target)
    else:
        os.link(temp, target)


def export(folder, side, tier, target, label=None, stop=None, progress=lambda s: None):
    stop = stop or threading.Event()
    engine.check(stop)
    level = TIERS.index(tier)
    folder, target = Path(folder), Path(target)
    require(side in ('a', 'b') and target.suffix.lower() == '.rjuice', 'Select A or B and a .rjuice destination.')
    if target.exists():
        raise FileExistsError('Choose a new file name. Existing snapshots are preserved.')
    if not insights.base_ready(folder):
        insights.build_base(folder, stop, lambda n, t: progress(t))
    counts = Counter()
    sha = hashlib.sha256()
    docs = set()
    with closing(insights.open_cache(folder)) as db, lookup.connection(folder/'Index.sqlite3', stop) as raw:
        db.set_progress_handler(stop.is_set, 10000)
        info = insights.metadata(raw)
        indexed = json.loads(raw.execute('select val from meta where key=?', (side,)).fetchone()[0])[1]
        meta = header(dict(tier=tier, label=label if label is not None else info['labels']['ab'.index(side)],
                           parser=info['parser'], indexed=indexed))
        streams = [('O', objects(db, raw, side, level, docs, stop)), ('E', edges(db, side, stop)),
                   ('R', rewards(db, raw, side, stop, progress))]
        if level:
            streams.append(('F', files(raw, side, level, stop)))
        if level >= 2:
            streams.append(('D', texts(raw, side, level, docs, stop)))
        with tempfile.TemporaryDirectory(prefix='.rjuice-', dir=target.parent) as stage:
            temp = Path(stage)/'export'
            with temp.open('xb') as out:
                def write(data):
                    sha.update(data)
                    out.write(data)

                def frame(tag, payload):
                    require(len(payload) <= (MAX_TEXT if tag == 'D' else MAX) + BLOCK, 'Snapshot block too large.')
                    write(FRAME.pack(tag.encode(), len(payload)))
                    write(payload)

                write(MAGIC)
                frame('H', encode(meta))
                for tag, stream in streams:
                    name = TABLES[tag]
                    progress('Exporting ' + name)
                    counts[name] = 0
                    chunk = bytearray()
                    for row in stream:
                        counts[name] += 1
                        if counts[name] % 25000 == 0:
                            progress(f'Exporting {name}  ·  {counts[name]:,}')
                        if tag == 'D':
                            # Retain the reader's zlib blocks for very large text libraries.
                            frame(tag, row)
                            continue
                        if chunk and len(chunk) + len(row) > BLOCK:
                            frame(tag, zstd.compress(chunk, level=6))
                            chunk.clear()
                        require(len(row) <= MAX, 'Definition exceeds the snapshot block limit.')
                        chunk.extend(row)
                    if chunk:
                        frame(tag, zstd.compress(chunk, level=6))
                if level:
                    require(counts['files'] == indexed, 'Incomplete inventory.')
                frame('Z', encode(counts))
                out.write(sha.digest())
                out.flush()
                os.fsync(out.fileno())
            engine.check(stop)
            publish(temp, target)
    return dict(meta, counts=dict(counts), digest=sha.hexdigest(), size=target.stat().st_size)


def read_exact(src, n):
    data = src.read(n)
    require(len(data) == n, 'Incomplete snapshot.')
    return data


def read_header(src):
    require(read_exact(src, len(MAGIC)) == MAGIC, 'Unsupported .rjuice format or version.')
    tag, size = FRAME.unpack(read_exact(src, FRAME.size))
    require(tag == b'H' and 0 < size <= 4096, 'Invalid snapshot header.')
    return header(json.loads(read_exact(src, size).decode()))


def preview(path):
    path = Path(path)
    require(path.suffix.lower() == '.rjuice' and path.is_file() and not engine.reparse(path.lstat()),
            'Choose a regular .rjuice file.')
    with path.open('rb') as src:
        return read_header(src)


def inflate(body):
    decoder = zlib.decompressobj()
    raw = decoder.decompress(body, MAX_TEXT + 1)
    require(decoder.eof and not decoder.unused_data and len(raw) <= MAX_TEXT, 'Invalid text block.')
    return raw.decode()


def unpack(data):
    decoder = zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max: 25})
    raw = decoder.decompress(data, MAX + 1)
    require(decoder.eof and not decoder.unused_data and 0 < len(raw) <= MAX, 'Invalid compressed block.')
    return raw


def deserialize(tag, block, level):
    if tag == 'F':
        pos = 0
        while pos < len(block):
            i = block.index(b'\0', pos)
            path = relative(block[pos:i].decode())
            size, kind, digest = FILE.unpack_from(block, i + 1)
            pos = i + 1 + FILE.size
            stamp = None
            if level >= 2:
                stamp, = STAMP.unpack_from(block, pos)
                pos += STAMP.size
            kind = kind.decode()
            require(kind in catalog.KINDS and size < 2**63)
            yield path, size, kind, None if kind == '!' else digest, stamp
        return
    require(block.endswith(b'\n'))
    for line in block.split(b'\n')[:-1]:
        row = json.loads(line.decode())
        require(type(row) is list and len(row) == (7 if tag == 'O' else 4))
        relative(row[0])
        require(all(isinstance(x, str) and len(x) <= 32768 and '\0' not in x for x in row[1:3]))
        if tag == 'O':
            path, name, category, uid, sha, stats, tech = row
            require(isinstance(uid, str) and len(uid) <= 1024 and isinstance(sha, str)
                    and re.fullmatch('[a-fA-F0-9]{64}', sha) and type(stats) is dict
                    and type(tech) is dict and (level >= 2 or not tech))
            for val in stats.values():
                require(isinstance(val, list) and len(val) == 3 and type(val[1]) is bool
                        and type(val[2]) is int and isinstance(val[0], str) and len(val[0]) <= 48
                        and definitions.VALUE.fullmatch('myStat ' + val[0])
                        and abs(Decimal(val[0]).as_tuple().exponent) <= 48)
            yield path, name, category, uid, bytes.fromhex(sha), insights.dump(stats), insights.dump(tech)
        elif tag == 'E':
            require(type(row[3]) is int and row[3] >= 0)
            yield row
        else:
            require(type(row[3]) is dict)
            yield None, *row[:3], insights.dump(row[3])


def reward_index(db, stop):
    """Include standalone shared lists and compare the selected build's resolved rewards."""
    from itertools import groupby
    rows = db.execute('select path,name,category,details from rewards order by path,id')
    for path, group in groupby(rows, key=lambda row: row[0]):
        engine.check(stop)
        sha = hashlib.sha256()
        for _, name, category, details in group:
            sha.update(encode([name, category, details]))
        db.execute("""insert into reward_index values(?,?,?,
                   coalesce((select uid from objects where path=?),''),?)""",
                   (path, name, category, path, sha.digest()))


def store_records(src, db, meta, stop, progress, disk_limit):
    length = os.fstat(src.fileno()).st_size
    level = TIERS.index(meta['tier'])
    tags = 'OER' + ('F' if level else '') + ('D' if level >= 2 else '')
    counts = {TABLES[t]: 0 for t in tags}
    sha = hashlib.sha256()
    start = src.tell()
    src.seek(0)
    sha.update(read_exact(src, start))
    expected = None
    last = -1
    used = expanded = 0
    step = -1
    statements = {t: f'insert into {name} values('+','.join('?'*n)+')'
                  for (t, name), n in zip(TABLES.items(), (7, 4, 5, 5, 3))}
    while True:
        engine.check(stop)
        head = read_exact(src, FRAME.size)
        kind, n = FRAME.unpack(head)
        tag = kind.decode('ascii')
        require(0 < n <= (MAX_TEXT if tag == 'D' else MAX) + BLOCK)
        body = read_exact(src, n)
        sha.update(head)
        sha.update(body)
        if tag == 'Z':
            require(n <= 1024 and json.loads(body.decode()) == counts and expected is None,
                    'Snapshot counts or text sections are incomplete.')
            require(read_exact(src, 32) == sha.digest() and not src.read(1), 'Snapshot checksum mismatch.')
            break
        require(tag in tags and tags.index(tag) >= last, 'Unexpected snapshot section.')
        last = tags.index(tag)
        name = TABLES[tag]
        percent = int(src.tell()*100/length)
        if percent != step:
            step = percent
            progress(f'Importing {name}  ·  {percent}%')
        block = body if tag == 'D' else unpack(body)
        used += len(block)
        require(used <= disk_limit, 'Import exceeds available disk space or size limit.')
        if tag == 'D':
            digest, seq, end = PART.unpack_from(block)
            require(end in (0, 1) and (seq == 0 if expected is None else expected == (digest, seq)))
            expected = None if end else (digest, seq+1)
            data = block[PART.size:]
            expanded += len(inflate(data))
            require(expanded <= 128*1024**3, 'Indexed text exceeds the import limit.')
            db.execute(statements[tag], (digest, seq, data))
            counts[name] += 1
        else:
            before = db.total_changes
            db.executemany(statements[tag], deserialize(tag, block, level))
            counts[name] += db.total_changes - before
        require(counts[name] <= 50_000_000 and (tag != 'F' or counts[name] <= meta['indexed']))
    if level:
        require(counts['files'] == meta['indexed'], 'Incomplete file inventory.')
    progress('Checking references and building local search indexes')
    if level:
        require(not db.execute('''select 1 from objects o left join files f using(path)
                                  where o.digest is not f.digest or f.kind!='T' limit 1''').fetchone(),
                'Definition and inventory do not agree.')
    if level >= 2:
        table = 'objects' if level == 2 else 'files'
        where = "where kind='T'" if level == 3 else ''
        require(not db.execute(f'select digest from {table} {where} except select digest from texts limit 1').fetchone(),
                'Missing indexed text.')
        require(not db.execute(f'select digest from texts except select digest from {table} {where} limit 1').fetchone(),
                'Unreferenced indexed text.')
    db.execute('create index outgoing on edges(path)')
    db.execute('create index incoming on edges(target)')
    db.execute('create index reward_path on rewards(path)')
    reward_index(db, stop)
    result = dict(meta, counts=counts, digest=sha.hexdigest(), size=length)
    db.execute('insert into info values(?)', (insights.dump(result),))
    db.commit()
    return result


def library_path(data):
    directory = Path(data)/'PortableSnapshots'
    if directory.exists():
        require(directory.is_dir() and not engine.reparse(directory.lstat()), 'Invalid snapshot library.')
    return directory


def cache_path(data, digest):
    require(re.fullmatch('[a-f0-9]{64}', digest))
    return library_path(data)/(digest + '.sqlite3')


def install(path, data, stop=None, progress=lambda s: None, confirmed=None):
    """Build a disposable cache privately. No supplied SQL, filenames or archive extraction."""
    stop = stop or threading.Event()
    engine.check(stop)
    path = Path(path)
    meta = preview(path)
    require(confirmed is None or confirmed == meta, 'Snapshot changed since preview.')
    directory = library_path(data)
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.import-', dir=directory) as stage:
        cache = Path(stage)/'cache'
        limit = min(32*1024**3, max(0, shutil.disk_usage(stage).free - 128*BLOCK))
        try:
            with closing(sqlite3.connect(cache)) as db, path.open('rb') as src:
                db.executescript(SCHEMA)
                db.set_progress_handler(stop.is_set, 10000)
                require(read_header(src) == meta)
                result = store_records(src, db, meta, stop, progress, limit)
        except (sqlite3.Error, zstd.ZstdError, zlib.error, struct.error, OverflowError, RecursionError) as exc:
            engine.check(stop)
            raise ValueError(f'Cannot import snapshot · {exc}') from exc
        engine.check(stop)
        target = cache_path(data, result['digest'])
        try:
            publish(cache, target)
        except FileExistsError:
            require(read_info(target) == result, 'Existing cache conflict.')
        return result


def read_info(path):
    require(path.is_file() and not engine.reparse(path.lstat()))
    with lookup.connection(path, threading.Event()) as db:
        result = json.loads(db.execute('select meta from info').fetchone()[0])
        require(result['digest'] == path.stem)
        header({key: result[key] for key in ('tier', 'parser', 'label', 'indexed')})
        return result


def library(data):
    result = []
    for path in library_path(data).glob('*.sqlite3'):
        if re.fullmatch('[a-f0-9]{64}', path.stem):
            try:
                result.append(read_info(path))
            except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
                continue
    return sorted(result, key=lambda x: (x['label'], TIERS.index(x['tier']), x['digest']))


def remove(data, digest):
    path = cache_path(data, digest)
    read_info(path)
    path.unlink()
