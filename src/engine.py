"""Read-only local scan. Each run publishes one directory and one SQLite transaction."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib, json, os, sqlite3, stat, tempfile, time, uuid
from contextlib import closing
from threading import Event
from layouts import VERSION, compare, parse, linediff

APP=Path(__file__).resolve().parent
import sys
HOME=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else APP
INSTALLED=(HOME/'installed.flag').is_file()
STATE=Path(os.environ['LOCALAPPDATA'])/'Rejuice' if INSTALLED else HOME
DATA=STATE/'Data'
SUB=Path("hunter/game system data/juice/item")
PROFILES=('Schematics','Item folder','Game Files')
STATES=('Unchanged','Changed','A only','B only','Unresolved')
RAW_LIMIT=128*1024
PREVIEW_LIMIT=4*1024*1024

class Cancelled(Exception):
    pass

def error_text(exc):
    # Avoid passing localized Windows error messages directly into the UI and reports.
    if isinstance(exc,OSError) and exc.errno is not None:
        import errno
        reasons={errno.ENOENT:'File or folder not found',errno.EACCES:'Access denied',
                 errno.ENOSPC:'Insufficient disk space',errno.EEXIST:'File already exists',
                 errno.ENOTDIR:'Expected a folder',errno.EINVAL:'Invalid path or argument',
                 errno.EBUSY:'File or folder in use',errno.EROFS:'Read-only file system'}
        code=getattr(exc,'winerror',None) or exc.errno
        reason=reasons.get(exc.errno,'File operation failed')
        if getattr(exc,'winerror',None) in (32,33):reason='File in use by another process'
        return f'{reason} (error {code})'+(f' · {exc.filename}' if exc.filename else '')
    return str(exc) or type(exc).__name__

def check(event):
    if event.is_set():
        raise Cancelled("Canceled")

def reparse(s):
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)

def folder(root):
    name=str(root).strip()
    if not name or name.startswith(('\\\\','//')):
        raise ValueError("Select a local raw_files folder.")
    path=Path(name)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError("Enter an absolute local path.")
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))==4:
            raise ValueError("Network drives are unsupported.")
    dest=path/SUB
    for p in [*reversed(dest.parents),dest]:
        try:
            s=p.lstat()
        except OSError as e:
            raise ValueError(f"Folder missing or unreadable · {p}") from e
        if reparse(s) or not stat.S_ISDIR(s.st_mode):
            raise ValueError(f"Link or invalid folder · {p}")
    return dest

def schematic(name):
    low=name.lower()
    return low.startswith('prototype_layout') and low.endswith('.mitem')

def inventory(dest,profile,stop):
    entries=[]
    with os.scandir(dest) as it:
        for entry in it:
            check(stop)
            if profile==PROFILES[0] and not schematic(entry.name):
                continue
            try:
                if entry.is_dir(follow_symlinks=False) and not reparse(entry.stat(follow_symlinks=False)):
                    continue
            except OSError:
                pass
            entries.append(entry.name)
    if not entries:
        raise ValueError(f"No matching files · {dest}")
    return sorted(entries,key=str.casefold)

def readfile(path,stop):
    s=path.lstat()
    if reparse(s) or not stat.S_ISREG(s.st_mode):
        raise OSError("Skipped link or special file")
    digest=hashlib.sha256()
    buf=bytearray()
    with path.open('rb') as src:
        while chunk:=src.read(256*1024):
            check(stop)
            digest.update(chunk)
            if len(buf)<RAW_LIMIT:
                buf.extend(chunk[:RAW_LIMIT-len(buf)])
        after=os.fstat(src.fileno())
    if (s.st_size,s.st_mtime_ns,s.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise OSError("File changed during scan")
    return dict(sha=digest.hexdigest(),size=s.st_size,raw=bytes(buf),status="ok",error="")

def scan(dest,names,stop,progress):
    records={}
    budget=48*1024*1024
    for idx,name in enumerate(names):
        check(stop)
        if idx%64==0 or idx+1==len(names):
            progress(idx+1,len(names))
        rel=(SUB/name).as_posix()
        try:
            f=readfile(dest/name,stop)
        except OSError as e:
            records[rel]=dict(status="Read error",error=error_text(e),size=None,sha=None)
            continue
        records[rel]=f
        if schematic(name):
            try:
                if f['size']>RAW_LIMIT:
                    raise ValueError("Layout exceeds 128 KiB")
                text=f['raw'].decode('utf-8-sig')
                f['lines']=text.splitlines()
                if len(f['lines'])>2000:
                    raise ValueError("Layout exceeds 2,000 lines")
                f['object']=parse(text)
            except (UnicodeError,ValueError) as e:
                f.update(status="Check format",error=str(e))
        if 'object' not in f:
            if len(f['raw'])>budget:
                del f['raw']
            else:
                budget-=len(f['raw'])
        else:
            del f['raw']
    return records

def file_rows(a,b,stop):
    out=[]
    remaining=PREVIEW_LIMIT
    for path in sorted(a.keys()|b.keys()):
        check(stop)
        x,y=a.get(path),b.get(path)
        if any(f and f['sha'] is None for f in (x,y)):
            state=4
        elif not x or not y:
            state=2 if x else 3
        else:
            state=int(x['sha']!=y['sha'])
        item={'path':path,'state':state}
        for key,f in [('a',x),('b',y)]:
            if f:
                item[key]={k:f[k] for k in ('sha','size','status','error')}
                if 'object' in f:
                    item[key]['uid']=f['object']['uid']
        if (state!=0 or any(f and f['error'] for f in (x,y))) and not any(
            f and 'object' in f for f in (x,y)):
            for key,f in [('a',x),('b',y)]:
                if not f or 'raw' not in f or remaining<=0:
                    continue
                try:
                    raw=f['raw']
                    if b'\0' in raw:
                        continue
                    text=raw.decode('utf-8-sig',errors='strict' if len(raw)==f['size'] else 'replace')
                    lines=text.splitlines()
                    preview=[s[:650] for s in lines[:350]]
                    if len(raw)>remaining:
                        continue
                    remaining-=len(raw)
                    item[key].update(lines=preview,cut=len(raw)!=f['size'] or preview!=lines)
                except UnicodeError:
                    pass
            if all(not f or 'lines' in item[key] for f,key in [(x,'a'),(y,'b')]):
                item['diff'],item['cut']=linediff(item.get('a',{}).get('lines',[]),item.get('b',{}).get('lines',[]),50)
        out.append(item)
    return out

def summary(rows,files):
    states=Counter(f['state'] for f in files)
    return dict(counts=[states[k] for k in range(5)],pairs=sum(bool(r['a'] and r['b']) for r in rows),
                effects=sum(bool(r['changed']) for r in rows),fields=sum(len(r['changed']) for r in rows),
                pvp=sum(k.endswith("PvP") for r in rows for k in r['changed']),
                flags=sum(r['flag'] for r in rows),icons=sum(r['icon'] for r in rows),
                missing=sum(r['missing'] for r in rows),moves=sum(r['moved'] for r in rows),
                errors=sum(bool(f.get(k,{}).get('error')) for f in files for k in ('a','b')),
                ambiguous=sum(r['duplicate'] or r['uncertain'] for r in rows))

def database(data):
    data.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(data/'echo.sqlite3',timeout=10)
    if db.execute('pragma user_version').fetchone()[0] not in (0,1):
        db.close()
        raise ValueError('This workspace needs a newer version of .rejuice.')
    db.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
          id TEXT PRIMARY KEY, created TEXT, profile TEXT, parser TEXT,
          labels TEXT, roots TEXT, summary TEXT, seconds REAL);
        CREATE TABLE IF NOT EXISTS snapshots(
          run TEXT, side TEXT, path TEXT, size INTEGER, sha256 TEXT,
          status TEXT, error TEXT, uid TEXT, PRIMARY KEY(run,side,path));
        CREATE INDEX IF NOT EXISTS lookup ON snapshots(uid);
        CREATE TABLE IF NOT EXISTS preferences(kind TEXT,name TEXT,payload TEXT,PRIMARY KEY(kind,name)) WITHOUT ROWID;
    """)
    if db.execute('pragma user_version').fetchone()[0]==0:db.execute('pragma user_version=1')
    return db

def history(data=DATA):
    if not (data/'echo.sqlite3').exists():
        return []
    with closing(database(data)) as db:
        db.row_factory=sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM runs ORDER BY rowid DESC")]

def run(roots,labels,profile,stop=None,progress=lambda pct,msg:None,data=DATA,incremental=True):
    from reports import write
    start=time.monotonic()
    stop=stop or Event()
    if len(roots)!=2 or len(labels)!=2 or any(not t.strip() for t in labels) or profile not in PROFILES:
        raise ValueError("Choose two sources, two labels and a valid profile.")
    check(stop)
    progress(0,'Checking sources')
    if profile==PROFILES[2]:
        import catalog
        return catalog.run(roots,labels,stop,progress,data,incremental)
    dirs=[folder(root) for root in roots]
    if any(data.resolve().is_relative_to(d.parents[len(SUB.parts)-1]) for d in dirs):
        raise ValueError("The data folder must be outside the export.")
    inputs=[inventory(d,profile,stop) for d in dirs]
    scans=[]
    for i,(dest,names) in enumerate(zip(dirs,inputs)):
        def update(n,total):
            progress(2+39*(i+n/total),f"{'AB'[i]}  ·  {n:,} / {total:,} Files")
        scans.append(scan(dest,names,stop,update))
    check(stop)
    progress(81,'Comparing UIDs and field values')
    # A changing file list is not a valid basis for inferring presence or absence.
    for i,dest in enumerate(dirs):
        if folder(roots[i])!=dest or inventory(dest,profile,stop)!=inputs[i]:
            raise ValueError(f"Export contents changed during the scan · {dest}")
    rows=compare(*scans)
    for row in rows:
        if row['duplicate'] or (row['a'] and row['b']):
            continue
        path=(row['a'] or row['b'])['path']
        other=scans[1 if row['a'] else 0].get(path)
        if other and other['error']:
            row['uncertain']=True
            row['unreadable']=True
    files=file_rows(*scans,stop)
    stats=summary(rows,files)
    stamp=datetime.now().astimezone()
    rid=stamp.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]
    info=dict(id=rid,created=stamp.isoformat(timespec='seconds'),profile=profile,parser=VERSION,
              labels=list(labels),sizes=list(map(len,scans)),stats=stats,states=STATES)
    check(stop)
    progress(86,'Creating offline report')
    data.mkdir(parents=True,exist_ok=True)
    target=data/rid
    with tempfile.TemporaryDirectory(dir=data,prefix='.work-') as tmp:
        bundle=Path(tmp)/'Report'
        bundle.mkdir()
        write(bundle,info,rows,files,roots,stop)
        check(stop)
        progress(93,'Saving history')
        with closing(database(data)) as db,db:
            for i,records in enumerate(scans):
                def entries():
                    for path,f in records.items():
                        check(stop)
                        yield (rid,'AB'[i],path,f['size'],f['sha'],f['status'],f['error'],f.get('object',{}).get('uid'))
                db.executemany('INSERT INTO snapshots VALUES (?,?,?,?,?,?,?,?)',entries())
            seconds=time.monotonic()-start
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                       (rid,info['created'],profile,VERSION,json.dumps(labels),json.dumps(list(map(str,roots))),
                        json.dumps(stats),seconds))
            check(stop)
            bundle.rename(target)
    progress(100,'Report saved')
    return dict(info,seconds=time.monotonic()-start,directory=target)

def report_path(folder):
    fresh=folder/'Rejuice.html'
    return fresh if fresh.is_file() else folder/'ECHO.html'
