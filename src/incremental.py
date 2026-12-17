"""Bounded reuse of a completed local file index. No writes to earlier runs."""
from contextlib import contextmanager,closing
from pathlib import Path
import json,re,sqlite3,struct,tempfile
import engine

HEAD=struct.Struct('<iqqc32s')


@contextmanager
def baseline(data,root,stop,enabled):
    if enabled:
        # A previous raw_files scan can seed the raw branch of a full season (and conversely).
        season=(root/'raw_files').is_dir()
        def scope(old):
            if old==root:return ('','')
            if season and old==root/'raw_files':return ('raw_files/','')
            if root.name.lower()=='raw_files' and old==root.parent:return ('','raw_files/')
            return None
        # Either side of an earlier run may now be A or B.
        for run in engine.history(data):
            engine.check(stop)
            if run['profile']!='Game Files' or not re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{8}',run['id']):continue
            path=data/run['id']/'Index.sqlite3'
            try:
                if not any(scope(Path(s)) for s in json.loads(run['roots'])):continue
                if engine.reparse(path.parent.lstat()) or engine.reparse(path.lstat()):continue
                previous=sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
            except (ValueError,TypeError,OSError,sqlite3.Error):continue
            with closing(previous):
                try:
                    meta=dict(previous.execute('select key,val from meta'))
                    info=json.loads(meta['info'])
                    if info['id']!=run['id'] or info['profile']!='Game Files':continue
                    choices=[(s,scope(Path(json.loads(meta[s])[0]))) for s in 'ab']
                    side,paths=next((s,p) for s,p in choices if p)
                    previous.execute(f'select path,size,stamp,kind,sha,error,doc from {side} limit 0')
                    previous.execute('select digest,body from docs limit 0')
                except (KeyError,ValueError,TypeError,IndexError,StopIteration,sqlite3.Error):continue
                yield previous,side,run['id'],paths
                return
    yield None


@contextmanager
def manifest(cache,stage,prefix,stop):
    if not cache:
        yield None
        return
    db,side,_,(current,old)=cache
    if current and current!=prefix:
        yield None
        return
    prefix=old+prefix[len(current):]
    # Segmented text is reconstructed by segments.complete. Retry all previous read errors.
    sql=f"""select path,size,stamp,kind,sha from {side}
        where error='' and length(sha)=32 and stamp>0 and
        (kind in ('B','P','L') or (kind='T' and doc is not null and size<=33554432))"""
    args=()
    if prefix:
        sql+=' and path>=? and path<?'
        args=(prefix,prefix[:-1]+'0')
    with tempfile.TemporaryDirectory(dir=stage,prefix='.manifest-') as tmp:
        path=Path(tmp)/'files'
        try:
            with path.open('wb',buffering=1<<20) as f:
                for i,(name,size,stamp,kind,sha) in enumerate(db.execute(sql+' order by path',args)):
                    if i%2048==0:engine.check(stop)
                    key=name[len(prefix):].encode('utf8')
                    if not key:continue
                    f.write(HEAD.pack(len(key),size,stamp,kind.encode('ascii'),sha))
                    f.write(key)
                f.write(b'\0'*4)
        except sqlite3.DatabaseError:
            yield None
            return
        yield path


def cached_text(cache,digest):
    row=cache[0].execute('select body from docs where digest=?',(digest,)).fetchone()
    if not row or not row[0]:
        raise ValueError('Cached text is missing. Run again with Incremental disabled.')
    return row[0]
