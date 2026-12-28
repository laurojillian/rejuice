"""Read-only, path-aligned browsing of one or two local snapshot caches."""
from contextlib import ExitStack
from decimal import Decimal
import json
import threading

import catalog
import definitions
import engine
import lookup
import snapshots as snap

PAGE = 100
CHARS = 24000
STATES = ('All', 'Differences', 'Changed', 'A only', 'B only', 'Unchanged', 'Unknown')


def scopes(a, b=None):
    level = min(snap.TIERS.index(x['tier']) for x in (a, b) if x)
    return ['Definitions', 'Loot & rewards'] + (['Files'] if level else []) + (
        ['Indexed text'] if level >= 2 else [])


def pretty(val):
    if val is None:
        return '—'
    return format((Decimal(val[0])*100).normalize(), 'f')+'%' if val[1] else val[0]


def numbers(a, b):
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        if x and y and x[1] == y[1]:
            delta = definitions.delta(*[dict(raw=v[0], percent=v[1]) for v in (x, y)])
            if delta == '0':
                continue
        else:
            delta = ''
        yield f'{key}\n    {pretty(x)}   →   {pretty(y)}    {delta}'


class Search:
    """Keep query hits on disk for fast page changes. Use on one worker thread."""
    def __init__(self, data, a, b=None, stop=None):
        self.stop = stop or threading.Event()
        self.stack = ExitStack()
        self.sides = [a] + ([b] if b else [])
        self.allowed = scopes(a, b)
        self.total = 0
        self.term = ''
        try:
            self.db = self.stack.enter_context(lookup.connection(snap.cache_path(data, a['digest']), self.stop))
            if b:
                uri = snap.cache_path(data, b['digest']).resolve().as_uri()+'?mode=ro&immutable=1'
                self.db.execute('attach ? as other', (uri,))
            self.db.execute('pragma trusted_schema=off')
        except Exception:
            self.close()
            raise

    def close(self):
        self.stack.close()

    def text_hits(self, query, progress):
        db = self.db
        db.execute('drop table if exists temp.hits')
        db.execute('create temp table hits(digest blob primary key,seq integer) without rowid')
        for side in ('main', 'other')[:len(self.sides)]:
            # The same digest may occur on both sides. Search each shared document once.
            skip = '' if side == 'main' else (' where not exists (select 1 from main.texts x '
                                               'where x.digest=t.digest and x.seq=0)')
            scanned = 0
            for digest, seq, body in db.execute(f'select digest,seq,body from {side}.texts t'+skip):
                engine.check(self.stop)
                if query.casefold() in snap.inflate(body).casefold():
                    db.execute('insert or ignore into hits values(?,?)', (digest, seq))
                scanned += 1
                if scanned % 5000 == 0:
                    progress(f'Searching indexed text  ·  {"A" if side=="main" else "B"}  ·  {scanned:,} blocks')

    def find(self, scope='Definitions', query='', state='All', progress=lambda s: None):
        snap.require(scope in self.allowed and state in STATES, 'Unsupported search for this edition.')
        db = self.db
        engine.check(self.stop)
        self.total = 0
        query = query.strip()
        self.term = ''
        if scope == 'Indexed text':
            snap.require(query, 'Enter a phrase to search indexed text.')
            self.text_hits(query, progress)
            self.term = query
        file_mode = scope == 'Files' or (scope == 'Indexed text' and all(
            m['tier'] == 'Full Text' for m in self.sides))
        table = 'reward_index' if scope == 'Loot & rewards' else ('files' if file_mode else 'objects')
        dual = len(self.sides) == 2
        if dual:
            status = """case when a.path is null then 'B only' when b.path is null then 'A only'
                        when a.digest is null or b.digest is null then 'Unknown'
                        when a.digest=b.digest then 'Unchanged' else 'Changed' end"""
        else:
            status = "'Available'"
        db.execute("drop table if exists temp.results")
        db.execute("create temp table results(path text,state text,name text,category text)")
        progress('Matching relative paths')
        sqls = [('main', 'a', 'other', 'b')]
        if dual:
            sqls.append(('other', 'b', 'main', 'a'))
        for base, x, peer, y in sqls:
            source = f'{base}.{table} {x}'
            where = []
            params = {}
            if dual:
                source += f' left join {peer}.{table} {y} on {x}.path={y}.path'
                if x == 'b':
                    where.append('a.path is null')
                if state == 'Differences':
                    where.append("("+status+") != 'Unchanged'")
                elif state != 'All':
                    params['state'] = state
                    where.append("("+status+") = :state")
            aliases = ('a', 'b') if dual else ('a',)
            names = ('main', 'other') if dual else ('main',)
            if self.term:
                where.append('('+' or '.join(f'{alias}.digest in (select digest from hits)' for alias in aliases)+')')
            elif query:
                params['query'] = query
                match = [f'instr(lower({x}.path),lower(:query))']
                for alias in aliases:
                    cols = ('kind',) if file_mode else ('uid', 'name', 'category')
                    match += [f'instr(lower({alias}.{col}),lower(:query))' for col in cols]
                    if len(query) >= 8 and all(c in '0123456789abcdefABCDEF' for c in query):
                        match.append(f'instr(hex({alias}.digest),upper(:query))')
                if scope == 'Loot & rewards':
                    match += [f'exists(select 1 from {n}.rewards r where r.path={x}.path and '
                              'instr(lower(r.details),lower(:query)))' for n in names]
                where.append('('+' or '.join(match)+')')
            cols = "'',"+x+'.kind' if file_mode else (f'{x}.name,{x}.category' if not dual else
                                                     'coalesce(b.name,a.name),coalesce(b.category,a.category)')
            clause = ' where '+' and '.join(where) if where else ''
            db.execute(f'insert into results select {x}.path,{status},{cols} from {source}'+clause, params)
        self.total = db.execute('select count(*) from results').fetchone()[0]
        return self.page(0)

    def page(self, offset):
        rows = [dict(r) for r in self.db.execute('select * from results where rowid>? order by rowid limit ?',
                                                (offset, PAGE))]
        return self.total, rows

    def detail(self, path, mode='Overview', part=None, page=0):
        snap.relative(path)
        snap.require(mode in ('Overview', 'Links', 'Loot & rewards', 'Source') and min(page, part or 0) >= 0)
        blocks = []
        values = []
        more = False
        for i, meta in enumerate(self.sides):
            engine.check(self.stop)
            prefix = ('main', 'other')[i]
            lines = ['AB'[i]+'   /   '+meta['label']]
            def get(table):
                return self.db.execute(f'select * from {prefix}.{table} where path=?', (path,)).fetchone()
            obj, file = get('objects'), get('files')
            vals = json.loads(obj['stats']) if obj else {}
            values.append(vals)
            reward = get('reward_index')
            if not (obj or file or reward):
                lines.append('Absent from this snapshot’s coverage.')
            elif mode == 'Overview':
                if obj:
                    lines.extend([obj['category']+'   ·   '+obj['name'], 'UID    '+(obj['uid'] or '—')])
                if file:
                    lines.append(f'{catalog.KINDS[file["kind"]]}   ·   {file["size"]:,} bytes')
                    if file['stamp'] is not None:
                        lines.append(f'Indexed timestamp    {file["stamp"]}')
                if reward:
                    lines.append('Reward data    '+reward['category']+'   ·   '+reward['name'])
                if file or obj:
                    digest = (file or obj)['digest']
                    lines.append('SHA-256    '+(digest.hex() if digest else 'Unreadable'))
                if vals:
                    lines.extend(['', 'CONFIGURATION VALUES'])
                    lines.extend(f'{k}    {pretty(v)}   ·   L{v[2]}' for k, v in vals.items())
                if obj:
                    lines.extend(f'{k}    {v}' for k, v in json.loads(obj['technical']).items() if v)
            elif mode == 'Links':
                uid = (obj['uid'] if obj else '') or path
                for title, condition, args in [('Outgoing', 'path=?', (path,)),
                                                ('Incoming', 'target in (?,?)', (uid, path))]:
                    rows = self.db.execute(f'select * from {prefix}.edges where {condition} limit 101 offset ?',
                                           (*args, page*100)).fetchall()
                    more |= len(rows) > 100
                    lines.append('\n'+title)
                    for r in rows[:100]:
                        lines.append(f'L{r["line"]}   {r["kind"]}   '+r['target' if title=='Outgoing' else 'path'])
                    if not rows:
                        lines.append('No links on this page.')
            elif mode == 'Loot & rewards':
                for r in self.db.execute(f'select * from {prefix}.rewards where path=?', (path,)):
                    lines.extend([r['category']+'   ·   '+r['name'], json.dumps(json.loads(r['details']),
                                                                             indent=2, ensure_ascii=False)])
                if len(lines) == 1:
                    lines.append('No structured reward records for this path.')
            else:
                digest = (file or obj)['digest'] if file or obj else None
                count = self.db.execute(f'select count(*) from {prefix}.texts where digest=?', (digest,)).fetchone()[0]
                seq = part or 0
                if self.term and part is None:
                    hit = self.db.execute('select seq from hits where digest=?', (digest,)).fetchone()
                    if hit:
                        seq = hit[0]
                row = self.db.execute(f'select body from {prefix}.texts where digest=? and seq=?', (digest, seq)).fetchone()
                if row:
                    body = snap.inflate(row[0])
                    lines.append(f'Section {seq+1:,} of {count:,}')
                    if self.term and part is None:
                        match = body.casefold().find(self.term.casefold())
                        if match >= 0:
                            lines.extend(['', 'FIRST MATCH', body[max(0, match-80):match+len(self.term)+140]])
                    lines.extend(['', body])
                else:
                    lines.append(f'No indexed text for this section. Available sections: {count:,}.')
            content = '\n'.join(lines)
            if mode != 'Links':
                more |= len(content) > (page+1)*CHARS
                content = content[page*CHARS:(page+1)*CHARS]
            blocks.append(content)
        intro = path
        if mode == 'Overview' and len(values) == 2 and page == 0:
            changes = list(numbers(*values))
            if changes:
                intro += '\n\nNUMERIC CHANGES   /   A → B\n'+'\n'.join(changes)
        return intro, blocks, more
