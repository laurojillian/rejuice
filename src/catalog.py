"""SQLite-backed full directory comparison. The helper sends a stream of binary records."""
from pathlib import Path
import contextlib,os,sqlite3,struct,subprocess,time,threading,uuid,json,zlib,shutil
import engine,incremental,performance
from datetime import datetime
from engine import check,Cancelled,APP,DATA,STATES
from contextlib import closing

VERSION="0.9.2"
PROFILE="Game Files"
HEADER=struct.Struct('<iiqqc32s')
READER=APP/'bin'/'RejuiceReader.dll'
KINDS={'T':'Text','B':'Binary / empty','L':'Large binary','P':'Hash only','!':'Error'}
def root_path(root):
    name=str(root).strip()
    path=Path(name)
    if not name or name.startswith(('\\\\','//')) or not path.is_absolute() or '..' in path.parts or path==Path(path.anchor):
        raise ValueError('Choose a local export folder.')
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))==4:
            raise ValueError("Network drives are unsupported.")
    for p in [*reversed(path.parents),path]:
        if engine.reparse(p.lstat()) or not p.is_dir():
            raise ValueError(f'Invalid folder · {p}')
    return path

def open_db(path,stop=None):
    db=sqlite3.connect(path)
    db.executescript('''PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA wal_autocheckpoint=8192;
       PRAGMA temp_store=FILE; PRAGMA locking_mode=EXCLUSIVE;
       CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, digest BLOB UNIQUE NOT NULL, body BLOB NOT NULL);
       CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, val TEXT);
    ''')
    db.execute(f"pragma cache_size=-{getattr(stop,'budget',1024)*128}")
    db.execute(f"pragma threads={min(4,getattr(stop,'workers',1)-1)}")
    return db

def records(root,stop,cache=None,stage=None):
    def branch(folder,prefix):
        with incremental.manifest(cache,stage,prefix,stop) as manifest:
            with contextlib.closing(stream_records(folder,stop,manifest)) as batch:
                for path,*fields in batch:
                    yield (prefix+path,*fields)
    for folder,prefix in performance.branches(root):
        check(stop)
        yield from branch(folder,prefix)

def stream_records(root,stop,manifest=None):
    with performance.reader(root,stop,manifest) as proc:
        read=proc.stdout.read
        while True:
            size=read(4)
            if len(size)!=4:
                check(stop)
                raise OSError('Reader stopped · '+proc.stderr.read(2048).decode('utf-8','replace'))
            plen=int.from_bytes(size,'little')
            if not plen:break
            elen,tlen,n,ticks,k,sha=HEADER.unpack(read(HEADER.size))
            if plen>200000 or not 0<=elen<=200000 or not 0<=tlen<40000000:
                raise ValueError('Invalid data block')
            path=read(plen).decode('utf-8')
            err=read(elen).decode('utf-8')
            body=read(tlen)
            if len(body)!=tlen:raise EOFError('Incomplete file')
            yield path,n,ticks,k.decode(),sha,err,body
        if proc.wait()!=0:
            raise OSError(proc.stderr.read(2048).decode('utf-8','replace'))

def ingest(db,side,root,stop,progress,cache=None,stage=None):
    assert side in ('a','b')
    db.execute(f'''CREATE TABLE IF NOT EXISTS {side}(path TEXT PRIMARY KEY, size INTEGER, stamp INTEGER,
      kind TEXT, sha BLOB, error TEXT, doc INTEGER) WITHOUT ROWID''')
    n=total=reused=saved=0
    batch=[]
    last=time.monotonic()
    def flush():
        db.executemany(f'INSERT OR REPLACE INTO {side} VALUES(?,?,?,?,?,?,?)',batch)
        batch.clear()
    with contextlib.closing(records(root,stop,cache,stage)) as stream:
        for path,size,stamp,kind,digest,error,body in stream:
            check(stop)
            n+=1
            total+=size
            doc=None
            hit=kind.islower()
            if hit:
                reused+=1
                saved+=size
                kind=kind.upper()
            if kind=='T':
                row=db.execute('SELECT id FROM docs WHERE digest=?',(digest,)).fetchone()
                if not row and hit:body=incremental.cached_text(cache,digest)
                doc=row[0] if row else db.execute('INSERT INTO docs(digest,body) VALUES(?,?)',(digest,body)).lastrowid
            batch.append((path,size,stamp,kind,digest if not error else None,error,doc))
            if len(batch)>=1000:
                flush()
                if n%10000==0:db.commit()
                if time.monotonic()-last>.5:
                    last=time.monotonic()
                    progress(side,n,total,path)
    flush()
    if not n:raise ValueError(f'Empty export · {root}')
    reuse=dict(files=reused,bytes=saved,scanned=n-reused,source=cache[2] if cache else None,side=cache[1] if cache else None)
    db.execute('INSERT INTO meta VALUES(?,?)',('reuse_'+side,json.dumps(reuse)))
    db.execute('INSERT INTO meta VALUES(?,?)',(side,json.dumps([str(root),n,total])))
    db.commit()
    progress(side,n,total,'✓')
    return n,total


def index_words(db,stop,progress):
    mark=db.execute("select val from meta where key='word_position'").fetchone()
    if not mark:db.execute('begin')
    # One row per distinct document. No duplicate copy inside FTS, no word positions.
    db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(body,content='',detail=none,
        columnsize=0,tokenize='unicode61 remove_diacritics 0')""")
    count=db.execute('SELECT count(*) FROM docs').fetchone()[0]
    db.execute("INSERT INTO words(words,rank) VALUES('automerge',8)")
    db.execute("INSERT INTO words(words,rank) VALUES('pgsz',8192)")
    pos=int(mark[0]) if mark else 0
    def save():
        db.execute("insert or replace into meta values('word_position',?)",(str(pos),))
        db.commit()
    last=time.monotonic()
    for doc,blob in db.execute('SELECT id,body FROM docs WHERE id>? ORDER BY id',(pos,)):
        check(stop)
        text=zlib.decompress(blob)
        db.execute('INSERT INTO words(rowid,body) VALUES(?,cast(? as text))',(doc,text))
        pos=doc
        if pos%5000==0:save()
        if pos%100==0 and time.monotonic()-last>.6:
            progress(pos,count)
            last=time.monotonic()
    save()
    progress(pos,count)

def compare_paths(db,stop,progress):
    db.execute('begin')
    db.execute('''CREATE TABLE files(
        id INTEGER PRIMARY KEY, path TEXT NOT NULL, state INTEGER, ext TEXT,
        da INTEGER, db INTEGER, category TEXT)''')
    # Merge both primary key-ordered tables, preserving paths even if a side failed.
    def ext(p):return os.path.splitext(p)[1].lower()
    db.create_function('suffix',1,ext,deterministic=True)
    total=sum(json.loads(db.execute('SELECT val FROM meta WHERE key=?',(s,)).fetchone()[0])[1] for s in 'ab')
    db.execute("""INSERT INTO files(path,state,ext,da,db,category)
        SELECT a.path,CASE WHEN a.error<>'' OR b.error<>'' THEN 4 WHEN b.path IS NULL THEN 2
             WHEN a.sha=b.sha THEN 0 ELSE 1 END,suffix(a.path),a.doc,b.doc,
             CASE WHEN a.doc IS NOT NULL OR b.doc IS NOT NULL THEN 'T' ELSE a.kind END
        FROM a LEFT JOIN b ON a.path=b.path""")
    progress(1,6)
    db.execute("""INSERT INTO files(path,state,ext,da,db,category)
        SELECT b.path,CASE WHEN b.error<>'' THEN 4 ELSE 3 END,suffix(b.path),NULL,b.doc,b.kind
        FROM b WHERE NOT EXISTS(SELECT 1 FROM a WHERE a.path=b.path)""")
    progress(2,6)
    for i,sql in enumerate(('state,id','ext,state','da','db')):
        check(stop)
        db.execute(f'CREATE INDEX idx{i} ON files({sql})'+(' WHERE '+sql+' IS NOT NULL' if i>=2 else ''))
        progress(i+3,6)
    db.execute('CREATE UNIQUE INDEX paths ON files(path)')
    counts=[0]*5
    for s,n in db.execute('SELECT state,count(*) FROM files GROUP BY state'):counts[s]=n
    sides=[]
    for side in 'ab':
        types={k:[n,size] for k,n,size in db.execute(f'SELECT kind,count(*),sum(size) FROM {side} GROUP BY kind')}
        sides.append(types)
    assert sum(v[0] for d in sides for v in d.values())==total
    return dict(counts=counts,kinds=sides,errors=counts[4],ambiguous=0,fields=0,effects=0,
                docs=db.execute("select count(*) from docs").fetchone()[0],
                exts=db.execute('SELECT ext,count(*) FROM files GROUP BY ext ORDER BY count(*) DESC').fetchall())

def finalize(stage,data,roots,labels,started,stop,progress):
    from overview import write_summary
    with closing(open_db(stage/'Index.sqlite3',stop)) as db:
        db.set_progress_handler(lambda: int(stop.is_set()),25000)
        sources=[json.loads(db.execute('SELECT val FROM meta WHERE key=?',(s,)).fetchone()[0]) for s in 'ab']
        if [str(x) for x in roots]!=[s[0] for s in sources]:
            raise ValueError('Source folders do not match')
        try:
            def save_stats(key,stats):
                db.execute("insert into meta values(?,?)",(key,json.dumps(stats)))
                db.commit()
            meta=dict(db.execute("select key,val from meta"))
            if 'paths_ready' not in meta:
                progress(70,'Matching file paths')
                stats=compare_paths(db,stop,lambda n,total:progress(70+8*n/total,f'Path index · {n}/{total}'))
                stats['reuse']=[json.loads(r[0]) for r in db.execute("select val from meta where key in ('reuse_a','reuse_b') order by key")]
                save_stats('paths_ready',stats)
            else:stats=json.loads(meta['paths_ready'])
            if 'segments_ready' not in meta:
                progress(78,'Building full-text index')
                index_words(db,stop,lambda n,total:progress(78+19*n/max(total,1),f'Full text · {n:,} / {total:,}'))
                check(stop)
                from segments import complete
                db.execute('begin')
                complete(db,roots,stats,stop,progress)
                save_stats('segments_ready',stats)
            else:stats=json.loads(meta['segments_ready'])
            db.execute('pragma optimize=0x10002')
            progress(98,'Checking file totals')
            if db.execute('PRAGMA quick_check').fetchone()!=('ok',):
                raise ValueError('SQLite integrity check failed')
        except sqlite3.OperationalError:
            check(stop)
            raise
        db.execute('PRAGMA locking_mode=NORMAL')
        stamp=datetime.now().astimezone()
        rid=stamp.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]
        meta=dict(id=rid,created=stamp.isoformat(timespec='seconds'),labels=labels,profile=PROFILE,parser=VERSION,
                  sizes=[s[1] for s in sources],bytes=[s[2] for s in sources],stats=stats,states=STATES)
        db.execute("INSERT OR REPLACE INTO meta VALUES('info',?)",(json.dumps(meta),))
        db.commit()
        db.execute("pragma wal_checkpoint(truncate)")
        db.execute("pragma journal_mode=delete")
    check(stop)
    write_summary(stage,meta)
    seconds=time.monotonic()-started
    target=data/rid
    with closing(engine.database(data)) as hist,hist:
        hist.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",(rid,meta['created'],PROFILE,VERSION,
            json.dumps(labels),json.dumps(list(map(str,roots))),json.dumps(stats),seconds))
        check(stop)
        stage.rename(target)
    progress(100,'Index saved')
    return dict(meta,directory=target,seconds=seconds)

ARCHIVE_NOTICE='SDF archives contain packed data. Select the extracted raw_files folder to search its contents.'

def archive_root(root):
    return root.name.lower() in ('sdf','sdf_streaming') or (root/'hunter'/'sdf').is_dir() or (root/'sdf').is_dir()

def run(roots,labels,stop,progress,data,use_cache=True):
    import tempfile
    started=time.monotonic()
    roots=[root_path(r) for r in roots]
    if any(archive_root(root) for root in roots):raise ValueError(ARCHIVE_NOTICE)
    if (roots[0]/'raw_files').is_dir() != (roots[1]/'raw_files').is_dir():
        raise ValueError('Choose two season folders or two matching export folders.')

    if not READER.is_file() or not (performance.RUNTIME.is_file() or shutil.which('dotnet')):
        raise ValueError('.rejuice Reader or the .NET runtime is missing. See README.md.')
    if any(data.resolve().is_relative_to(root) or root.is_relative_to(data.resolve()) for root in roots):
        raise ValueError('Choose an export outside the .rejuice data folder.')
    data.mkdir(exist_ok=True,parents=True)
    resumable=isinstance(stop,performance.Control)
    counts=None
    if resumable:
        counts=performance.inventory(roots,stop,progress)
        info=performance.forecast(counts,data)
        progress(4,performance.summary(info))
        if not stop.resume and info['peak']>info['free'] and not getattr(stop,'allow_low_space',False):
            raise ValueError('Estimated space exceeds free space. '+performance.summary(info))
    @contextlib.contextmanager
    def temporary():
        with tempfile.TemporaryDirectory(prefix='.full-',dir=data) as tmp:
            stage=Path(tmp)/'Report'
            stage.mkdir()
            yield stage
    job=performance.checkpoint(data,roots,labels,stop,use_cache,counts) if resumable else temporary()
    with job as stage:
        with closing(open_db(stage/'Index.sqlite3',stop)) as db:
            if resumable and stop.resume:
                progress(4,'Verifying checkpoint')
                if db.execute('pragma quick_check').fetchone()!=('ok',):raise ValueError('Invalid checkpoint. Start a new scan.')
            for i,(side,root) in enumerate(zip('ab',roots)):
                start=4+33*i if counts else 35*i
                if db.execute('select 1 from meta where key=?',(side,)).fetchone():
                    progress(start+33,side.upper()+' · Restored completed inventory')
                    continue
                def update(s,n,size,last):
                    pct=start+33*min(1,n/counts[i]['files']) if counts else start+(35 if last=='✓' else 34*n/(n+500000))
                    progress(pct,f'{s.upper()}  ·  {n:,} files  ·  {size/1e9:.2f} GB checked')
                progress(start,f'{side.upper()} · Scanning files recursively')
                partial=bool(db.execute("select 1 from sqlite_master where type='table' and name=?",(side,)).fetchone())
                if partial:
                    # Build a manifest from already committed rows. Missing files still enter the reader.
                    source=contextlib.nullcontext((db,side,'checkpoint',('','')))
                else:source=incremental.baseline(data,root,stop,use_cache)
                with source as cache:
                    if cache:progress(start,f'{side.upper()} · Checking previous snapshot {cache[2]}')
                    ingest(db,side,root,stop,update,cache,stage)
        return finalize(stage,data,roots,labels,started,stop,progress)
