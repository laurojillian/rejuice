"""Version storage, isolated from the immutable .rejuice comparison indexes."""
from contextlib import closing,contextmanager
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,tempfile,threading,zipfile,zlib
import engine,insights,lookup

NAME='Versions.sqlite3'
PACK='ECHO-Indexes.zip'
INDEXES=('Index.sqlite3',insights.NAME)
TYPES=('PTS','Live','Hotfix','Other')
RUN=re.compile(r'\d{8}-\d{6}-[a-f0-9]{8}')
MIB=1024**2

def size(n):
    for unit in ('B','KiB','MiB','GiB','TiB'):
        if abs(n)<1024 or unit=='TiB':return f'{n:,.1f} {unit}' if unit!='B' else f'{n:,} B'
        n/=1024

def plain(p):
    if engine.reparse(p.lstat()):raise ValueError('Links are not supported · '+str(p))
    return p

def runpath(data,rid):
    if not RUN.fullmatch(rid):raise ValueError('Invalid comparison ID')
    return plain(plain(Path(data))/rid)

def space(data,need):
    if shutil.disk_usage(data).free<need:raise ValueError('Free space required · '+size(need))

@contextmanager
def connect(data):
    data=Path(data)
    data.mkdir(exist_ok=True,parents=True)
    file=plain(data)/NAME
    if file.exists() or file.is_symlink():plain(file)
    with closing(sqlite3.connect(file,timeout=10)) as db:
        db.row_factory=sqlite3.Row
        db.execute('pragma foreign_keys=on')
        db.execute('pragma cache_size=-64000')
        db.execute('pragma temp_store=FILE')
        if db.execute('pragma user_version').fetchone()[0] not in (0,1):raise ValueError('Unsupported version store')
        db.executescript("""
        create table if not exists pools(id integer primary key,digest blob unique,files integer,bytes integer,errors integer);
        create table if not exists snapshots(id integer primary key,pool integer references pools,original text,label text,
           stage text,season text,stamp text,pos integer,hidden integer default 0,unique(pool,original));
        create table if not exists sources(run text,side text,snap integer references snapshots,root text,primary key(run,side));
        create table if not exists bodies(id integer primary key,sha blob unique,body blob not null);
        create table if not exists objects(id integer primary key,k text unique);
        create table if not exists entries(id integer primary key,obj integer references objects,body integer references bodies,
           name text,category text,path text,uid text,internal text,unique(obj,body,path));
        create table if not exists members(pool integer references pools,obj integer references objects,entry integer references entries,
           primary key(pool,obj)) without rowid;
        create index if not exists byobject on members(obj,pool);
        create table if not exists moved(run text,src text,dst text,sha blob,bytes integer,
          primary key(run,src,dst)) without rowid;
        create table if not exists tracked(pool integer references pools,path text,sha text,bytes integer,
          primary key(pool,path)) without rowid;
        create table if not exists rules(id integer primary key,kind text,pattern text,unique(kind,pattern));
        create table if not exists originals(sha blob primary key,bytes integer,body blob);
        create table if not exists kept(snap integer references snapshots,path text,sha blob references originals,primary key(snap,path));
        pragma user_version=1;
        """)
        yield db

def detect(label):
    season=re.search(r'\bY\d+[ ._-]*S\d+',label,re.I)
    stage='PTS' if re.search(r'\bpts\b',label,re.I) else 'Hotfix' if 'hotfix' in label.lower() else 'Live' if season or re.search(r'\b(live|release)\b',label,re.I) else 'Other'
    return stage,re.sub('[ ._-]','',season[0]).upper() if season else ''

def snapshots(db,hidden=False):
    return [dict(r) for r in db.execute("""select s.*,p.files,p.bytes,p.errors,
       (select count(*) from sources where snap=s.id) uses from snapshots s join pools p on s.pool=p.id
       where ? or hidden=0 order by pos,s.id""",(hidden,))]

def edit(db,sid,label,stage,season,hidden):
    if not label.strip() or stage not in TYPES:raise ValueError('Enter a version label and build type.')
    with db:db.execute('update snapshots set label=?,stage=?,season=?,hidden=? where id=?',
                         (label.strip(),stage,season.strip(),int(hidden),sid))

def move(db,sid,step):
    ids=[r['id'] for r in snapshots(db,True)]
    at=ids.index(sid)
    dest=at+step
    if 0<=dest<len(ids):
        ids.insert(dest,ids.pop(at))
        with db:db.executemany('update snapshots set pos=? where id=?',enumerate(ids,1))

def manifest(raw,s,stop,progress):
    # Include every path and original digest. Do not equate exports by root, timestamp or label.
    if s not in 'ab' or len(s)!=1:raise ValueError('Unknown side')
    h=hashlib.sha256()
    errors=count=0
    for path,sha,length,kind,error in raw.execute(f'select path,sha,size,kind,error from {s} order by path'):
        if count%50000==0:
            engine.check(stop)
            progress(f'{s.upper()} · Checking {count:,} indexed paths')
        if not sha or error:errors+=1
        h.update(f'{path}\0{length}\0{kind}\0{error}\0'.encode())
        h.update(sha or bytes(32))
        count+=1
    return h.digest(),count,errors

def capture(db,raw,analysis,s,pool,stop,progress):
    # Read each source document once per unique SHA. Existing bodies remain immutable.
    incoming={}
    for i,(payload,) in enumerate(analysis.execute('select payload from objects')):
        if i%5000==0:
            engine.check(stop)
            progress(f'{s.upper()} · Reading definition {i:,}')
        o=json.loads(payload)[s]
        if not o:continue
        incoming.setdefault(o['doc'],[]).append(o)
    from collections import Counter
    freq=Counter(o['uid'] for lst in incoming.values() for o in lst if o['uid'])
    known={h:i for i,h in db.execute('select id,sha from bodies')}
    keys={k:i for i,k in db.execute('select id,k from objects')}
    batch=[]
    def flush():
        db.executemany('insert or ignore into entries(obj,body,name,category,path,uid,internal) values(?,?,?,?,?,?,?)',batch)
        db.executemany('insert into members select ?,obj,id from entries where obj=? and body=? and path=?',
            ((pool,row[0],row[1],row[4]) for row in batch))
        batch.clear()
    for i,doc in enumerate(sorted(incoming)):
        if i%1000==0:
            engine.check(stop)
            progress(f'{s.upper()} · Storing {i:,} / {len(incoming):,} texts')
        for o in incoming[doc]:
            uid=o['uid']
            k='u:'+uid if uid and freq[uid]==1 else 'p:'+o['path']
            if k not in keys:keys[k]=db.execute('insert into objects(k) values(?)',(k,)).lastrowid
            sha=bytes.fromhex(o['sha'])
            if sha not in known:
                body=raw.execute('select body from docs where id=?',(doc,)).fetchone()
                if not body or not body[0]:raise ValueError('Text unavailable · '+o['path'])
                known[sha]=db.execute('insert into bodies(sha,body) values(?,?)',(sha,body[0])).lastrowid
            batch.append((keys[k],known[sha],o['name'],o['category'],o['path'],uid,o['internal']))
        if len(batch)>=1000:flush()
    flush()

def register(db,data,rid,stop,progress):
    path=runpath(data,rid)
    if db.execute('select count(*) from sources where run=?',(rid,)).fetchone()[0]==2:return False
    if not insights.ready(path):return False
    for file in INDEXES:plain(path/file)
    with lookup.connection(path/INDEXES[0],stop) as raw,closing(insights.open_cache(path)) as analysis,db:
        db.execute('begin immediate')
        meta=insights.metadata(raw)
        if meta['id']!=rid or meta['profile']!='Game Files':raise ValueError('Mismatched comparison')
        for i,s in enumerate('ab'):
            engine.check(stop)
            digest,count,errors=manifest(raw,s,stop,progress)
            if count!=meta['sizes'][i]:raise ValueError('Incomplete index · '+rid)
            # Missing hashes are not proof that two exports match.
            if errors:digest=hashlib.sha256(digest+(rid+s).encode()).digest()
            row=db.execute('select id from pools where digest=?',(digest,)).fetchone()
            if row:pool=row[0]
            else:
                pool=db.execute('insert into pools(digest,files,bytes,errors) values(?,?,?,?)',
                    (digest,count,meta['bytes'][i],errors)).lastrowid
                capture(db,raw,analysis,s,pool,stop,progress)
            label=meta['labels'][i]
            kind,season=detect(label)
            db.execute("""insert or ignore into snapshots(pool,original,label,stage,season,stamp,pos)
                select ?,?,?,?,?,?,coalesce(max(pos),0)+1 from snapshots""",(pool,label,label,kind,season,meta['created']))
            sid=db.execute('select id from snapshots where pool=? and original=?',(pool,label)).fetchone()[0]
            root=json.loads(raw.execute('select val from meta where key=?',(s,)).fetchone()[0])[0]
            db.execute('insert into sources values(?,?,?,?)',(rid,s,sid,root))
            engine.check(stop)
        find_moves(db,raw,rid,stop)
        return True

def find_moves(db,raw,rid,stop):
    # Unique old/new path candidates only, based on a real same-digest file pair.
    query="""with old as (select sha,min(f.path) path,min(size) bytes from files f join a using(path)
              where state=2 and length(sha)=32 and size>0 group by sha having count(*)=1),
            new as (select sha,min(f.path) path,min(size) bytes from files f join b using(path)
              where state=3 and length(sha)=32 and size>0 group by sha having count(*)=1)
            select old.path,new.path,sha,old.bytes from old join new using(sha,bytes)"""
    for src,dst,sha,n in raw.execute(query):
        engine.check(stop)
        db.execute('insert or ignore into moved values(?,?,?,?,?)',(rid,src,dst,sha,n))

def sync(data,stop=None,progress=lambda t:None):
    stop=stop or threading.Event()
    new=0
    with connect(data) as db:
        for run in reversed(engine.history(data)):
            engine.check(stop)
            if run['profile']=='Game Files':
                progress('Checking comparison · '+run['id'])
                new+=register(db,data,run['id'],stop,progress)
    return new

def stats(db):
    n,stored=db.execute('select count(*),coalesce(sum(length(body)),0) from bodies').fetchone()
    logical=db.execute("""select coalesce(sum(length(b.body)),0) from snapshots s join members m on m.pool=s.pool
        join entries e on e.id=m.entry join bodies b on e.body=b.id""").fetchone()[0]
    kept=db.execute('select coalesce(sum(length(body)),0) from originals').fetchone()[0]
    return dict(texts=n,stored=stored,reused=logical-stored,kept=kept,
                pools=db.execute('select count(*) from pools').fetchone()[0])

def disk(data):
    runs=[]
    for run in engine.history(data):
        if run['profile']!='Game Files':continue
        p=runpath(data,run['id'])
        def amount(file):
            return plain(p/file).stat().st_size if (p/file).is_file() else 0
        active=sum(amount(f) for f in INDEXES)
        packed=amount(PACK)
        runs.append(dict(id=run['id'],labels=' → '.join(json.loads(run['labels'])),active=active,packed=packed,
             state='Both' if packed and active else 'Packed' if packed else 'Ready' if insights.ready(p) else 'Needs analysis'))
    return runs


def stream(src,stop,dst=None,progress=lambda t:None):
    digest=hashlib.sha256()
    count=0
    while chunk:=src.read(MIB):
        engine.check(stop)
        digest.update(chunk)
        if dst:dst.write(chunk)
        count+=len(chunk)
        if count//MIB%64==0:progress('Processed '+size(count))
    return digest.hexdigest()

def checksum(file,stop):
    with plain(file).open('rb') as f:return stream(f,stop)

def verified(z,rid,stop,progress,dest=None):
    if sorted(z.namelist())!=sorted([*INDEXES,'manifest.json']):raise ValueError('Unexpected archive contents')
    meta=json.loads(z.read('manifest.json'))
    if meta['run']!=rid:raise ValueError('Wrong comparison archive')
    for f in INDEXES:
        progress('Checking '+f)
        with z.open(f) as src:
            if dest:
                with (dest/f).open('xb') as dst:sha=stream(src,stop,dst,progress)
            else:sha=stream(src,stop,progress=progress)
        if sha!=meta['hash'][f]:raise ValueError('Checksum mismatch · '+f)
    return meta

def inactive(path):
    for f in INDEXES:
        for ext in ('-wal','-shm','-journal'):
            if (path/(f+ext)).exists():raise ValueError('Close the comparison first.')

def pack(data,rid,stop,progress=lambda t:None):
    p=runpath(data,rid)
    dest=p/PACK
    inactive(p)
    with connect(data) as db:
        if db.execute('select count(*) from sources where run=?',(rid,)).fetchone()[0]!=2:
            raise ValueError('Sync the timeline before packing indexes.')
    if dest.exists() or dest.is_symlink():raise ValueError('Archive already exists. Restore first.')
    if not insights.ready(p):raise ValueError('Open Analysis before packing.')
    space(p,sum(plain(p/f).stat().st_size for f in INDEXES)+32*MIB)
    with tempfile.TemporaryDirectory(dir=p,prefix='.pack-') as name:
        tmp=Path(name)/PACK
        meta={'run':rid,'hash':{}}
        with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for f in INDEXES:
                progress('Compressing '+f)
                with (p/f).open('rb') as src,z.open(f,'w',force_zip64=True) as dst:
                    meta['hash'][f]=stream(src,stop,dst,progress)
            z.writestr('manifest.json',json.dumps(meta))
        with tmp.open('rb+') as fh:os.fsync(fh.fileno())
        with zipfile.ZipFile(tmp) as z:verified(z,rid,stop,progress)
        for f in INDEXES:
            if checksum(p/f,stop)!=meta['hash'][f]:raise ValueError('Index changed while packing.')
        engine.check(stop)
        inactive(p)
        if dest.exists():raise ValueError('Archive already exists.')
        tmp.rename(dest)
        # From here a failed cleanup leaves a complete, recoverable archive.
        for f in INDEXES:(p/f).unlink()
    return dest

def restore(data,rid,stop,progress=lambda t:None):
    p=runpath(data,rid)
    inactive(p)
    file=plain(p/PACK)
    with tempfile.TemporaryDirectory(dir=p,prefix='.restore-') as name:
        tmp=Path(name)
        with zipfile.ZipFile(file) as z:
            space(p,sum(z.getinfo(f).file_size for f in INDEXES)+32*MIB)
            meta=verified(z,rid,stop,progress,tmp)
        for f in INDEXES:
            if (p/f).exists() and checksum(p/f,stop)!=meta['hash'][f]:raise ValueError('Different active index · '+f)
        engine.check(stop)
        inactive(p)
        for f in INDEXES:
            if not (p/f).exists():(tmp/f).rename(p/f)
        if not insights.ready(p):raise ValueError('Restored comparison failed validation. Archive retained.')
        for f in INDEXES:
            if checksum(p/f,stop)!=meta['hash'][f]:raise ValueError('Restore failed. Archive retained.')
        file.unlink()
    return p

def retain(db,data,sid,chosen,stop):
    """Keep exact, hash-checked originals. Never follow a link out of an export."""
    chosen=Path(chosen)
    if not chosen.is_absolute() or '..' in chosen.parts:raise ValueError('Select an absolute local path.')
    for rid,s,root in db.execute('select run,side,root from sources where snap=? order by run desc',(sid,)):
        root=Path(root)
        if not chosen.is_relative_to(root) or s not in ('a','b'):continue
        rel=chosen.relative_to(root).as_posix().lower()
        file=runpath(data,rid)/INDEXES[0]
        if not file.exists():continue
        with lookup.connection(plain(file),stop) as raw:
            rec=raw.execute(f'select sha,size from {s} where path=? and error=?',(rel,'')).fetchone()
        if not rec:continue
        for parent in reversed(chosen.parents):plain(parent)
        if not plain(chosen).is_file() or chosen.stat().st_size>64*MIB:
            raise ValueError('Choose an indexed regular file up to 64 MiB.')
        with chosen.open('rb') as src:blob=src.read(64*MIB+1)
        if len(blob)!=rec[1] or hashlib.sha256(blob).digest()!=rec[0]:
            raise ValueError('Original differs from this snapshot. No copy saved.')
        compressed=zlib.compress(blob,6)
        engine.check(stop)
        with db:
            db.execute('insert or ignore into originals values(?,?,?)',(rec[0],len(blob),compressed))
            db.execute('insert or ignore into kept values(?,?,?)',(sid,rel,rec[0]))
        return rel
    raise ValueError('Select an indexed file under this version’s export root. Restore packed indexes first.')

def recover(db,sid,rel,dest):
    rec=db.execute('select k.sha,o.body from kept k join originals o on k.sha=o.sha where snap=? and path=?',(sid,rel)).fetchone()
    if not rec:raise ValueError('Copy missing')
    blob=zlib.decompress(rec[1])
    if hashlib.sha256(blob).digest()!=rec[0]:raise ValueError('Copy failed checksum verification.')
    with Path(dest).open('xb') as f:f.write(blob)

def forget(db,sid,rel):
    with db:
        db.execute('delete from kept where snap=? and path=?',(sid,rel))
        db.execute('delete from originals where not exists(select 1 from kept where kept.sha=originals.sha)')

def compact(data):
    with connect(data) as db:
        space(data,(data/NAME).stat().st_size*2+32*MIB)
        db.execute('vacuum')
        if db.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('Version store failed validation.')
