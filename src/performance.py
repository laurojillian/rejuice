"""Local scan controls, metadata-only preflight and private resumable jobs."""
from pathlib import Path
import contextlib,ctypes,hashlib,json,os,re,shutil,sqlite3,subprocess,threading,time,uuid
import engine

RUNTIME=engine.APP/'runtime'/'dotnet.exe'
READER=engine.APP/'bin'/'RejuiceReader.dll'
BUDGETS=(512,1024,2048,4096)
WORKERS=(1,2,4,6,8,12,16,24,32)
MIB=1<<20
JOB=re.compile(r'[0-9a-f]{32}')
if os.name=='nt':
    from ctypes import wintypes
    win=ctypes.WinDLL('kernel32',use_last_error=True)
    win.CreateEventW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.BOOL,wintypes.LPCWSTR]
    win.CreateEventW.restype=wintypes.HANDLE
    for func in (win.CloseHandle,win.SetEvent,win.ResetEvent):func.argtypes=[wintypes.HANDLE]

class Control(threading.Event):
    def __init__(self,workers=6,budget=1024,resume=None):
        super().__init__()
        if workers not in WORKERS or budget not in BUDGETS:raise ValueError('Invalid scan limits.')
        if resume is not None and not JOB.fullmatch(resume):raise ValueError('Invalid recovery ID.')
        self.workers=min(workers,max(1,budget//128),os.cpu_count() or 1)
        self.budget=budget
        self.resume=resume
        self.job=None
        self.running=threading.Event()
        self.running.set()
        self.lock=threading.Lock()
        self.handle=None
        self.paused_at=None
        self.started=time.monotonic()

    def pause(self,paused):
        with self.lock:
            if paused and not super().is_set() and self.running.is_set():
                self.paused_at=time.monotonic()
                self.running.clear()
                if self.handle:win.ResetEvent(self.handle)
            elif not paused and self.paused_at is not None:
                self.started+=time.monotonic()-self.paused_at
                self.paused_at=None
                self.running.set()
                if self.handle:win.SetEvent(self.handle)

    def set(self):
        super().set()
        self.pause(False)

    def is_set(self):
        self.running.wait()
        return super().is_set()

    def eta(self,pct):
        elapsed=(self.paused_at or time.monotonic())-self.started
        if not 0<pct<100 or elapsed<2:return ''
        secs=min(3599999,max(1,round(elapsed*(100-pct)/pct)))
        return f'   ·   ETA ~{secs//3600:d}h {secs//60%60:02d}m {secs%60:02d}s'

    @contextlib.contextmanager
    def gate(self,env):
        if os.name!='nt':
            yield
            return
        env['REJUICE_GATE']='Local\\Rejuice-'+uuid.uuid4().hex
        with self.lock:
            self.handle=win.CreateEventW(None,True,self.running.is_set(),env['REJUICE_GATE'])
            if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        try:yield
        finally:
            with self.lock:
                win.CloseHandle(self.handle)
                self.handle=None

@contextlib.contextmanager
def reader(root,stop,arg=None):
    env=os.environ.copy()
    env.pop('REJUICE_GATE',None)
    exe=str(RUNTIME) if RUNTIME.is_file() else shutil.which('dotnet')
    if not exe or not READER.is_file():raise ValueError('Reader missing. Extract the complete .rejuice package.')
    if RUNTIME.is_file():
        env.update(DOTNET_ROOT=str(RUNTIME.parent),DOTNET_MULTILEVEL_LOOKUP='0')
    env['DOTNET_CLI_TELEMETRY_OPTOUT']='1'
    if isinstance(stop,Control):
        env['REJUICE_WORKERS']=str(stop.workers)
        env['DOTNET_GCHeapHardLimit']=format(stop.budget*MIB*3//4,'X')
    engine.check(stop)
    with stop.gate(env) if isinstance(stop,Control) else contextlib.nullcontext():
        with subprocess.Popen([exe,str(READER),str(root)]+([str(arg)] if arg else []),
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,bufsize=1<<20,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            done=threading.Event()
            def watch():
                while not done.wait(.12):
                    if stop.wait(0):
                        if proc.poll() is None:proc.kill()
                        return
            watcher=threading.Thread(target=watch,daemon=True)
            watcher.start()
            try:yield proc
            finally:
                done.set()
                if proc.poll() is None:proc.kill()
                watcher.join()
                engine.check(stop)

def branches(root):
    import catalog
    if not (root/'raw_files').is_dir():
        yield root,''
        return
    for name in ('raw_files','images','materials','models','sounds'):
        folder=root/name
        if folder.exists():yield catalog.root_path(folder),name+'/'

def inventory(roots,stop,progress):
    import catalog
    results=[]
    for i,root in enumerate(roots):
        root=catalog.root_path(root)
        if catalog.archive_root(root):raise ValueError(catalog.ARCHIVE_NOTICE)
        files=size=small=paths=errors=0
        digest=hashlib.sha256()
        for folder,prefix in branches(root):
            progress(i*2, 'Inventory · '+('AB'[i])+' · '+(prefix or folder.name))
            with reader(folder,stop,'--inventory') as proc:
                out,err=proc.communicate()
                engine.check(stop)
                if proc.returncode:raise ValueError('Inventory failed · '+err.decode('utf8','replace')[:240])
            n,b,s,p,e,h=out.split()
            files+=int(n);size+=int(b);small+=int(s);paths+=int(p)+len(prefix)*int(n);errors+=int(e)
            digest.update(prefix.encode()+h)
        if not files:raise ValueError('No readable files in '+str(root))
        results.append(dict(files=files,size=size,small=small,paths=paths,errors=errors,signature=digest.hexdigest()))
    return results

def forecast(counts,data):
    # Approximate path tables, indexes, text compression and temporary space.
    files=sum(x['files'] for x in counts)
    size=sum(x['size'] for x in counts)
    small=sum(x['small'] for x in counts)
    paths=sum(x['paths'] for x in counts)
    estimate=int(files*360+3*paths+small*.15)
    for row in engine.history(data):
        if row['profile']!='Game Files' or not re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{8}',row['id']):continue
        ref=data/row['id']/'Index.sqlite3'
        prev=sum(json.loads(row['summary'])['counts'])
        if ref.is_file() and prev and .5*files<=2*prev<=2*files:
            estimate=int(ref.stat().st_size*files/(2*prev)*1.12)
            break
    free=shutil.disk_usage(data if data.exists() else data.parent).free
    estimate=max(MIB,estimate)
    return dict(files=files,size=size,index=estimate,peak=int(estimate*1.6)+256*MIB,free=free)

def weighted(pct,incremental):
    """Match the progress bar to indexing work as well as file reading."""
    steps=[(0,0),(4,10 if incremental else 6),(70,31 if incremental else 50),
           (78,37 if incremental else 55),(97,74 if incremental else 82),
           (98,86 if incremental else 91),(100,100)]
    for (x,a),(y,b) in zip(steps,steps[1:]):
        if pct<=y:return a+(pct-x)*(b-a)/(y-x)
    return 100

def summary(info):
    from vault import size
    return f"{info['files']:,} files · {size(info['size'])} input · ~{size(info['index'])} index · ~{size(info['peak'])} peak · {size(info['free'])} free"

def jobs(data):
    for path in sorted(data.glob('.scan-*'),reverse=True):
        if not JOB.fullmatch(path.name[6:]) or engine.reparse(path.lstat()):continue
        try:
            job=json.loads((path/'job.json').read_text('utf8'))
            if job['id']==path.name[6:] and len(job['labels'])==len(job['roots'])==2:yield job
        except (OSError,ValueError,TypeError,KeyError):continue

@contextlib.contextmanager
def exclusive(path):
    # SQLite releases the lock even after a hard process stop.
    with contextlib.closing(sqlite3.connect(path,timeout=0)) as lock:
        try:lock.execute('begin exclusive')
        except sqlite3.OperationalError:raise ValueError('This job is open in another .rejuice window.') from None
        yield

def discard(data,key):
    if not any(j['id']==key for j in jobs(data)):raise ValueError('Unknown checkpoint.')
    folder=data/('.scan-'+key)
    if folder.resolve().parent!=data.resolve() or engine.reparse(folder.lstat()):raise ValueError('Invalid checkpoint path.')
    with exclusive(folder/'lock.db'):
        (folder/'job.json').rename(folder/'discarded.json')
    shutil.rmtree(folder)

@contextlib.contextmanager
def checkpoint(data,roots,labels,stop,cache,counts):
    key=stop.resume or uuid.uuid4().hex
    job=dict(id=key,roots=list(map(str,roots)),labels=list(labels),incremental=cache,counts=counts,format=1)
    directory=data/('.scan-'+key)
    stage=directory/'Report'
    if not stop.resume:
        stage.mkdir(parents=True)
        (directory/'job.json').write_text(json.dumps(job),'utf8')
    elif not stage.is_dir() or any(engine.reparse(p.lstat()) for p in (directory,stage)):
        raise ValueError('Checkpoint is unavailable.')
    with exclusive(directory/'lock.db'):
        if stop.resume:
            old=json.loads((directory/'job.json').read_text('utf8'))
            if job!=old or any(d['errors'] for d in counts):
                raise ValueError('Sources changed or could not be verified. Start a new comparison.')
        stop.job=key
        yield stage
        (directory/'job.json').unlink(missing_ok=True)
    shutil.rmtree(directory,ignore_errors=True)
    stop.job=None
