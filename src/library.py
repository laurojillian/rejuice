"""Private preferences, trusted local backups and side-by-side restoration."""
import hashlib,json,os,re,sqlite3,tempfile,zipfile,sys,platform
from pathlib import Path
from contextlib import closing
import engine,vault,performance

ROOTS={'echo.sqlite3','Versions.sqlite3','Watchlist.sqlite3','Version-History.html'}
MANIFEST='ECHO-backup.json'
PREF=engine.STATE/'library.json'

def active():
    if not PREF.exists():return engine.DATA
    try:
        folder=Path(json.loads(PREF.read_text('utf8'))['library'])
        if folder.is_absolute() and not str(folder).startswith('\\\\') and (folder/'echo.sqlite3').is_file():return folder
    except (OSError,ValueError,TypeError,KeyError):pass
    raise ValueError('The linked workspace is unavailable. Reconnect its drive or choose an existing Data folder. Your saved link has been kept.')

def activate(data):
    import catalog
    data=catalog.root_path(data)
    if not (data/'echo.sqlite3').is_file():raise ValueError('Choose a .rejuice Data directory.')
    vault.plain(data/'echo.sqlite3')
    with closing(sqlite3.connect((data/'echo.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('select id,created,profile,parser,labels,roots,summary,seconds from runs limit 0')
    engine.history(data)
    PREF.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',dir=PREF.parent,delete=False,encoding='utf8') as fp:
        json.dump({'library':str(data)},fp)
    Path(fp.name).replace(PREF)
    return data

def options(data,kind):
    if not (data/'echo.sqlite3').is_file():return {}
    with closing(engine.database(data)) as db:
        return {k:json.loads(v) for k,v in db.execute('select name,payload from preferences where kind=? order by name collate nocase',(kind,))}

def save(data,kind,name,value):
    name=name.strip()
    if not name or len(name)>120:raise ValueError('Choose a name with 1 to 120 characters.')
    with closing(engine.database(data)) as db,db:
        if value is None:db.execute('delete from preferences where kind=? and name=?',(kind,name))
        else:db.execute('insert or replace into preferences values(?,?,?)',(kind,name,json.dumps(value)))

def detect(folder):
    import catalog
    path=catalog.root_path(folder)
    if path.name.casefold()=='hunter' and path.parent.name.casefold()=='raw_files':path=path.parent
    if path.name.casefold()=='raw_files':return [path]
    if (path/'raw_files').is_dir():return [catalog.root_path(path/'raw_files')]
    out=[]
    for i,p in enumerate(path.iterdir()):
        if i>=1024:break
        if not engine.reparse(p.lstat()) and p.is_dir() and (p/'raw_files').is_dir():
            out.append(catalog.root_path(p/'raw_files'))
    return sorted(out,key=lambda p:(p.parent.stat().st_mtime_ns,p.parent.name))

def allowed(name):
    if name in ROOTS:return True
    parts=name.split('/')
    if len(parts)!=2 or not vault.RUN.fullmatch(parts[0]):return False
    file=parts[1]
    return file in (*vault.INDEXES,vault.PACK) or (not os.path.isreserved(file) and bool(re.fullmatch(r'[\w -][\w .-]*\.(?:html|json|md)',file)))

def files(data):
    vault.plain(data)
    for p in data.iterdir():
        if p.name in ROOTS:yield vault.plain(p)
        elif vault.RUN.fullmatch(p.name):
            for f in vault.plain(p).iterdir():
                if allowed(f.relative_to(data).as_posix()):yield vault.plain(f)

def move_bytes(src,dst,stop,tick):
    sha=hashlib.sha256()
    while True:
        engine.check(stop)
        buf=src.read(2<<20)
        if not buf:return sha.hexdigest()
        sha.update(buf)
        if dst:dst.write(buf)
        tick(len(buf))

def meter(stop,progress,total):
    done=0
    last=-1
    def tick(n):
        nonlocal done,last
        done+=n
        pc=int(99*done/max(1,total))
        if last!=pc:
            last=pc
            progress(pc,'Processing local backup · '+str(pc)+'%')
            engine.check(stop)
    return tick

def verify(z):
    names=z.namelist()
    if len(names)!=len(set(n.casefold() for n in names)) or MANIFEST not in names or z.getinfo(MANIFEST).file_size>8<<20:
        raise ValueError('Invalid backup directory.')
    manifest=json.loads(z.read(MANIFEST))
    entries=manifest['sha256']
    if manifest['format']!=1 or 'echo.sqlite3' not in entries or set(names)!={MANIFEST,*entries} or not all(allowed(n) for n in entries):
        raise ValueError('Unsupported or unsafe backup.')
    return entries

def backup(data,target,stop,progress):
    data=data.resolve()
    target=Path(target).resolve()
    if target.exists() or target.is_relative_to(data):raise ValueError('Choose a new ZIP outside the active library.')
    paths=list(files(data))
    if not (data/'echo.sqlite3').is_file():raise ValueError('There is no saved workspace yet.')
    state={p:(p.stat().st_size,p.stat().st_mtime_ns) for p in paths}
    size=sum(s for s,_ in state.values())
    vault.space(target.parent,size+32*performance.MIB)
    tick=meter(stop,progress,size*2)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        bundle=Path(tmp)/'backup.zip'
        checks={}
        with zipfile.ZipFile(bundle,'w',allowZip64=True) as z:
            for p in paths:
                name=p.relative_to(data).as_posix()
                if p.parent==data and p.suffix=='.sqlite3':
                    snap=Path(tmp)/p.name
                    with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(snap)) as dest:
                        src.backup(dest,pages=1024,progress=lambda *a:engine.check(stop))
                    p=snap
                with p.open('rb') as src,z.open(name,'w',force_zip64=True) as dest:
                    checks[name]=move_bytes(src,dest,stop,tick)
            z.writestr(MANIFEST,json.dumps(dict(format=1,sha256=checks)))
        if state!={p:(p.stat().st_size,p.stat().st_mtime_ns) for p in files(data)}:
            raise ValueError('The workspace changed. Close other .rejuice windows and retry.')
        with zipfile.ZipFile(bundle) as z:
            for name,digest in verify(z).items():
                with z.open(name) as src:
                    if move_bytes(src,None,stop,tick)!=digest:raise ValueError('Backup checksum mismatch.')
        engine.check(stop)
        bundle.rename(target)
    return target

def restore(archive,parent,stop,progress):
    with zipfile.ZipFile(archive) as z:
        entries=verify(z)
        size=sum(z.getinfo(n).file_size for n in entries)
        vault.space(parent,size+32*performance.MIB)
        tick=meter(stop,progress,size)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            data=Path(tmp)/'Data'
            for name,digest in entries.items():
                dest=data/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(name) as src,dest.open('xb') as out:
                    if move_bytes(src,out,stop,tick)!=digest:raise ValueError('Restored file failed verification.')
            for row in engine.history(data):
                if not vault.RUN.fullmatch(row['id']) or not (data/row['id']).is_dir():
                    raise ValueError('Incomplete comparison history.')
            engine.check(stop)
            folder=Path(parent)/('Rejuice-Restored-'+Path(tmp).name[3:])
            data.rename(folder)
    return folder

def diagnostics(data):
    return dict(version='0.9.4',windows=platform.release(),architecture=platform.machine(),
                sqlite=sqlite3.sqlite_version,python=platform.python_version(),cores=os.cpu_count(),
                bundled=bool(getattr(sys,'frozen',False)),reader=performance.READER.is_file(),
                comparisons=len(engine.history(data)),checkpoints=sum(1 for _ in performance.jobs(data)))

def coverage(roots):
    kinds={'raw_files','images','models','materials','sounds','sound','outputs','audio','voices'}
    def components(root):
        if not root.is_absolute() or not root.is_dir():return set()
        if root.name.casefold() in kinds:return {root.name.casefold()}
        return {key for key in kinds if (root/key).is_dir()}
    try:a,b=map(components,roots)
    except OSError:return ''
    if not a or not b or a==b:return ''
    return '\n'.join(side+' only: '+', '.join(sorted(diff)) for side,diff in [('A',a-b),('B',b-a)] if diff)
