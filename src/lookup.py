"""Read-only queries for one finished comparison. Result sets are disk-backed and paged."""
import json,re,sqlite3,zlib,os,uuid
import segments
from dataclasses import dataclass
from contextlib import contextmanager
from pathlib import Path
from engine import check,STATES,Cancelled
from catalog import KINDS

MODES=('Path','Full text','Substring','Reference','SHA-256')
FILTERS=('All','Differences',*STATES)
SCOPES=('A and B','Search A only','Search B only')
PAGE=100
@dataclass(frozen=True)
class Query:
    text:str=''
    mode:str=MODES[0]
    state:str=FILTERS[0]
    suffix:str=''
    scope:str=SCOPES[0]
    path:str=''

def tokens(text):
    return re.findall(r'[^\W_]+',text,re.UNICODE)

def snippet(body):
    return zlib.decompress(body).decode('utf-8')

def direct(db,doc):
    if not doc:return None
    data=db.execute('SELECT body FROM docs WHERE id=?',(doc,)).fetchone()[0]
    if data:return snippet(data)
    return next(segments.blocks(db,doc),(0,0,''))[2]

@contextmanager
def connection(path,stop):
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('pragma temp_store=FILE')
    db.execute('pragma cache_size=-64000')
    db.set_progress_handler(lambda:int(stop.is_set()),20000)
    try:
        check(stop)
        yield db
    except sqlite3.OperationalError:
        check(stop)
        raise
    finally:
        db.close()

def lookup(db,q,stop,progress=lambda s:None):
    """Populate a temporary table. Even exports of millions of hits need no list of paths in RAM."""
    mode=MODES.index(q.mode)
    scope=SCOPES.index(q.scope)
    state=FILTERS.index(q.state)
    term=q.text.strip()
    suffix=q.suffix.strip().lower()
    parts=[];params=[]
    if suffix:
        parts.append('f.ext=?')
        params.append('' if suffix=='(none)' else '.'+suffix.lstrip('.'))
    if state>=2:
        parts.append('f.state=?')
        params.append(state-2)
    elif state==1:parts.append('f.state<>0')
    if scope:
        side='ab'[scope-1]
        parts.append('f.state<>?')
        params.append(3 if side=='a' else 2)
        parts.append(f'(f.state<>4 OR EXISTS (SELECT 1 FROM {side} WHERE path=f.path))')
    for s in (q.path,term if mode==0 else ''):
        if s.strip():
            value=s.strip().replace('\\','/').lower()
            if '*' in value or '?' in value:
                parts.append('lower(f.path) GLOB ?')
                params.append(value.replace('[','[[]'))
            elif value.isascii():
                parts.append('instr(lower(f.path),?)>0')
                params.append(value)
            else:
                db.create_function('fold',1,str.casefold)
                parts.append('instr(fold(f.path),?)>0')
                params.append(value.casefold())
    if mode and not term:
        raise ValueError('Enter a search term or select Path mode.')
    if len(term)>2048:raise ValueError('Search term too long.')
    if mode==4 and not re.fullmatch('[a-fA-F0-9]{4,64}',term):
        raise ValueError('Enter at least four hexadecimal characters for the SHA-256 prefix.')
    extra=' WHERE '+' AND '.join(parts) if parts else ''
    if not parts and mode==0:
        db.execute('CREATE TEMP VIEW results AS SELECT id AS n,id AS fid,0 AS mask FROM files')
        return db.execute('SELECT max(id) FROM files').fetchone()[0] or 0
    db.execute('CREATE TEMP TABLE results(n INTEGER PRIMARY KEY, fid INTEGER, mask INTEGER)')
    sides=['da','db'] if not scope else [['da'],['db']][scope-1]
    if mode==0:
        db.execute('INSERT INTO results(fid,mask) SELECT f.id,0 FROM files f'+extra+' ORDER BY f.id',params)
    else:
        db.execute('CREATE TEMP TABLE candidate(id INTEGER PRIMARY KEY)')
        if mode in (1,3):
            words=tokens(term)
            if not words or len(words)>80:raise ValueError('Enter 1 to 80 words, a UID or a file path.')
            expr=' AND '.join('"'+w+'"' for w in words)
            db.execute('INSERT INTO candidate SELECT rowid FROM words WHERE words MATCH ?',(expr,))
            if mode==3:
                # Match literal identifiers, including underscores and paths, after fast token filtering.
                needle=term.casefold().replace('\\','/')
                db.create_function('intext',1,lambda b:int(needle in snippet(b).casefold().replace('\\','/')))
                db.execute('DELETE FROM candidate WHERE NOT intext((SELECT body FROM docs WHERE id=candidate.id))')
            for doc in segments.matches(db,words):
                if mode==1 or segments.contains(db,doc,needle,stop,True):
                    db.execute('INSERT OR IGNORE INTO candidate VALUES (?)',(doc,))
        elif mode==2:
            needle=term.casefold()
            limited=bool(parts) or scope
            if limited:
                db.execute("CREATE TEMP TABLE subset(id INTEGER PRIMARY KEY)")
                for d in sides:
                    db.execute('INSERT OR IGNORE INTO subset SELECT f.'+d+' FROM files f'+extra+
                               (' AND ' if extra else ' WHERE ')+f'f.{d} IS NOT NULL',params)
                count=db.execute('SELECT count(*) FROM subset').fetchone()[0]
                sql='SELECT d.id,d.body FROM subset AS s CROSS JOIN docs d ON d.id=s.id'
            else:
                count=db.execute('SELECT count(*) FROM docs').fetchone()[0]
                sql='SELECT id,body FROM docs'
            import time
            last=0
            for i,(ident,body) in enumerate(db.execute(sql),1):
                check(stop)
                if (needle in snippet(body).casefold() if body else segments.contains(db,ident,needle,stop)):
                    db.execute('INSERT INTO candidate VALUES (?)',(ident,))
                if i%50==0 and time.monotonic()-last>.45:
                    progress(f'Substring · {i:,} / {count:,} documents')
                    last=time.monotonic()
        db.execute('CREATE TEMP TABLE found(fid INTEGER PRIMARY KEY,mask INTEGER)')
        for d in sides:
            bit=1 if d=='da' else 2
            if mode==4:
                db.execute('INSERT INTO found SELECT f.id,? FROM '+d[1]+' s JOIN files f ON f.path=s.path '
                           'WHERE hex(s.sha) LIKE ? ON CONFLICT(fid) DO UPDATE SET mask=mask|excluded.mask',(bit,term.upper()+'%'))
            else:
                db.execute(f"""INSERT INTO found SELECT f.id,{bit} FROM candidate c CROSS JOIN files f
                    WHERE f.{d}=c.id ON CONFLICT(fid) DO UPDATE SET mask=mask|excluded.mask""")
        db.execute('INSERT INTO results(fid,mask) SELECT f.id,h.mask FROM found h CROSS JOIN files f '+
                   (' WHERE f.id=h.fid AND '+' AND '.join(parts) if parts else ' WHERE f.id=h.fid')+' ORDER BY h.fid',params)
        db.execute('DROP TABLE candidate')
        db.execute('DROP TABLE found')
    return db.execute('SELECT count(*) FROM results').fetchone()[0]

PAGE_SQL="""SELECT r.n,r.mask,f.*,a.size sa,b.size sb,lower(hex(a.sha)) ha,lower(hex(b.sha)) hb,
           a.kind ka,b.kind kb,a.error ea,b.error eb FROM results r
           JOIN files f ON r.fid=f.id LEFT JOIN a ON a.path=f.path LEFT JOIN b ON b.path=f.path
           WHERE r.n>=? ORDER BY r.n LIMIT ?"""
def page(db,index):
    return [dict(row) for row in db.execute(PAGE_SQL,(1+PAGE*index,PAGE))]

def export(db,directory,q,stop,progress=lambda s:None):
    import tempfile
    dest=directory/('Selection-'+uuid.uuid4().hex[:8]+'.json')
    meta=json.loads(db.execute("SELECT val FROM meta WHERE key='info'").fetchone()[0])
    count=db.execute("SELECT count(*) FROM results").fetchone()[0]
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        temp=Path(tmp)/'result'
        with temp.open('w',encoding='utf-8') as out:
            out.write(json.dumps(dict(id=meta['id'],labels=meta['labels'],filter=vars(q),count=count),ensure_ascii=False)[:-1]+',"files":[\n')
            for i,r in enumerate(db.execute(PAGE_SQL,(1,-1))):
                check(stop)
                if i%10000==0:progress(f'JSON · {i} / {count}')
                entry={'path':r['path'],'state':STATES[r['state']],'matches':['','A','B','A+B'][r['mask']]}
                for side in 'ab':
                    if r['k'+side]:
                        entry[side]=dict(size=r['s'+side],sha256=r['h'+side],kind=KINDS[r['k'+side]],error=r['e'+side])
                if i:out.write(',\n')
                out.write(json.dumps(entry,ensure_ascii=False))
            out.write('\n]}\n')
        check(stop)
        temp.rename(dest)
    return dest
