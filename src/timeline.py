"""Build the portable, offline multi-version report from the compact store."""
from pathlib import Path
from collections import defaultdict,Counter
from contextlib import closing
import base64,gzip,json,re,sqlite3,tempfile,threading
import balance,branding,definitions,engine,lookup,vault,patchintel

FILE='Version-History.html'
RULES=('Name','Path','Tag','Set','Category','UID','Exact file')
MARKER=re.compile(r'(?<![a-z0-9])(?:placeholder|unreleased|wip|work.in.progress|todo|do.not.use|unused)(?![a-z0-9])',re.I)
SET_ITEM=re.compile(r'^\s*(?:ArmorItem|Item)\s+.*=\s+.*\s([0-9A-Fa-f]{32})\s*$',re.M)
TAG=re.compile(r'^\s*ItemTag\s+.*?\s+(\S+)\s*$',re.M)

def rule(db,kind,value):
    if kind not in RULES or not value.strip():raise ValueError('Enter a non-empty watch rule.')
    if kind=='Exact file':
        value=value.strip().replace('\\','/').lower()
        if ':' in value or any(t in ('','.','..') for t in value.split('/')):raise ValueError('Enter the indexed relative file path.')
    with db:db.execute('insert or ignore into rules(kind,pattern) values(?,?)',(kind,value.strip()))

def legacy(data):
    p=data/'Watchlist.sqlite3'
    if not p.exists():return {}
    with closing(sqlite3.connect(vault.plain(p).resolve().as_uri()+'?mode=ro',uri=True)) as w:
        return {k:(path,needle) for k,path,needle in w.execute('select k,path,needle from watch')}

def tracked_files(db,data,stop):
    # The compact store keeps verified hashes for explicit watches, including binary assets.
    paths={p for k,(p,needle) in legacy(data).items() if k.startswith('f:')}
    paths.update(p for p, in db.execute("select pattern from rules where kind='Exact file'"))
    if not paths:return {}
    results={p:{} for p in paths}
    for pool, in db.execute('select distinct pool from snapshots where hidden=0'):
        for p,sha,n in db.execute('select path,sha,bytes from tracked where pool=?',(pool,)):
            if p in results:results[p][pool]=[sha,n]
        missing=[p for p in paths if pool not in results[p]]
        if not missing:continue
        for rid,s in db.execute('select run,side from sources join snapshots on snap=id where pool=? order by run desc',(pool,)):
            index=vault.runpath(data,rid)/'Index.sqlite3'
            if not index.is_file() or s not in ('a','b'):continue
            with lookup.connection(vault.plain(index),stop) as raw:
                for p in missing:
                    engine.check(stop)
                    hit=raw.execute(f'select sha,size from {s} where path=?',(p,)).fetchone()
                    if hit and not hit[0]:continue
                    sha,n=(hit[0].hex(),hit[1]) if hit else ('',0)
                    db.execute('insert or ignore into tracked values(?,?,?,?)',(pool,p,sha,n))
                    results[p][pool]=[sha,n]
            break
    return results


def lookup_sets(db):
    result=defaultdict(set)
    for name,body in db.execute("""select name,b.body from entries e join bodies b on b.id=e.body
                                   where path like '%.mgearset' and exists(
                                   select 1 from members m join snapshots s on m.pool=s.pool where m.obj=e.obj and m.entry=e.id and s.hidden=0)"""):
        for uid in SET_ITEM.findall(lookup.snippet(body)):result[uid.upper()].add(name)
    return result

def fields(docs,owner,category=""):
    """Stable numeric identities only. Drop ambiguous fields and moving positional replacements."""
    rows={}
    unsafe=set()
    last=None
    for ident,text in docs.items():
        if not text or len(text)>800000:continue
        parsed,uncertain=definitions.values(text)
        unsafe.update(uncertain)
        if last is not None and 'PrototypeLayoutReplaceValueEntry' in text:
            _,bad=definitions.compare_values(last,text)
            unsafe.update(bad)
        last=text
        for key,v in parsed.items():
            row=balance.field_row(key,v,v,[{},{}],owner)
            code=(key,row['unit'],row['mode'])
            direction=patchintel.increase_effect(row,category)
            rows.setdefault(code,[row['label'],row['unit'],row['mode'],key,{},direction])[4][ident]=[row['a']['display'],v['line']]
    ordered=[r for r in rows.values() if r[3] not in unsafe]
    ordered.sort(key=lambda r:(len({v[0] for v in r[4].values()})<2,len(r[4])==len(docs),r[2],r[0]))
    return ordered[:120],max(0,len(ordered)-120)

def review_label(name,internal,path,versions):
    text=' '.join((name,internal,path))
    flag=MARKER.search(text)
    if flag:return flag[0]
    # Only flag explicit Y/S tokens against the newest assigned visible season.
    codes=re.findall(r'(?<![A-Za-z0-9])Y(\d+)[_. -]*S(\d+)(?!\d)',text,re.I)
    if codes and versions:
        future=[(int(y),int(s)) for y,s in codes if len(y)<5 and len(s)<5 and (int(y),int(s))>max(versions)]
        if future:
            y,s=max(future)
            return f'Later season token Y{y}S{s}'
    return ''


def series(db,data,stop,progress):
    versions=vault.snapshots(db)
    if not versions:raise ValueError('Open Analysis on a Game Files comparison and sync at least one visible snapshot.')
    watch=legacy(data)
    paths={p for p,needle in watch.values()}
    rules=defaultdict(list)
    for kind,pattern in db.execute('select kind,pattern from rules'):rules[kind].append(pattern.casefold())
    def match(kind,text):
        return bool(rules[kind]) and any(q in text.casefold() for q in rules[kind])
    sets=lookup_sets(db)
    seasons=[tuple(map(int,m.groups())) for v in versions if (m:=re.fullmatch(r'Y(\d{1,4})S(\d{1,4})',v['season'],re.I))]
    pools=defaultdict(list)
    for i,version in enumerate(versions):pools[version['pool']].append(i)
    steps=defaultdict(list)
    for i,pool in enumerate(pools):
        progress(f'Grouping version {i+1} / {len(pools)}')
        for n,(obj,entry) in enumerate(db.execute('select obj,entry from members where pool=?',(pool,))):
            if n%10000==0:engine.check(stop)
            if obj not in steps:steps[obj]=[0]*len(versions)
            for x in pools[pool]:steps[obj][x]=entry
    used={e for step in steps.values() for e in step if e}
    entries={};identities={};marked=set();flags={};reused=defaultdict(set)
    for n,(entry,obj,k,name,cat,path,body,uid,internal) in enumerate(db.execute("""
       select e.id,obj,k,name,category,path,body,uid,internal from entries e join objects o on o.id=e.obj""")):
        if n%5000==0:
            progress(f'Building history · {n:,} definitions')
            engine.check(stop)
        if entry not in used:continue
        identities[obj]=k
        if path.endswith('.mgearset') and '/gear_brand_set_' in path:cat='Brand Set'
        entry_data=[name,cat,path,body]
        if uid in sets:entry_data.append(sorted(sets[uid]))
        entries[entry]=entry_data
        if k in watch or path in paths or match('Path',path) or match('Name',name) or match('UID',uid) or (
            cat.casefold() in rules['Category'] or match('Set',name) and path.endswith('.mgearset') or
            any(match('Set',s) for s in sets.get(uid,()))):
            marked.add(obj)
        flag=review_label(name,internal,path,seasons)
        if flag:flags[entry]=flag
        if cat!='Configuration':reused[body].add(obj)
    if rules['Tag']:
        progress('Checking exported tags')
        tagged=set()
        for body,blob in db.execute('select id,body from bodies'):
            engine.check(stop)
            if any(match('Tag',tag) for tag in TAG.findall(lookup.snippet(blob))):tagged.add(body)
        for obj,step in steps.items():
            if any(e and entries[e][3] in tagged for e in step):marked.add(obj)
    rows=[];details={};copies={};alerts=0
    budget=64000000
    for n,(obj,step) in enumerate(steps.items()):
        if n%2500==0:
            progress(f'Checking changes · {n:,} / {len(steps):,}')
            engine.check(stop)
        k=identities[obj]
        ids=list(dict.fromkeys(i for i in step if i))
        bodies=list(dict.fromkeys(entries[x][3] for x in ids))
        matches=[i for i in ids if i in flags]
        shared=[i for i in bodies if len(reused.get(i,()))>1]
        for body in shared:
            if body not in copies:copies[body]=sorted(reused[body])
        watched=obj in marked
        if watched and len(step)>1 and step[-1]!=step[-2]:alerts+=1
        rows.append([obj,k if k.startswith('u:') else '',step,int(watched),int(bool(matches)),int(bool(shared))])
        if not (len(ids)>1 or ((watched or matches) and len(details)<2000)):continue
        docs={};hashes={};lines={}
        for body in bodies:
            sha,blob=db.execute('select sha,body from bodies where id=?',(body,)).fetchone()
            text=lookup.snippet(blob)
            docs[body]=text
            hashes[body]=sha.hex()
        values,extra=fields(docs,k[2:] if k.startswith('u:') else '',entries[ids[-1]][1])
        # Preserve evidence for nonnumeric changes. Keep large files bounded.
        for body,text in docs.items():
            limit=min(160000,budget)
            budget-=min(limit,len(text))
            lines[body]=[text[:limit],len(text)>limit]
        details[obj]=dict(values=values,extra=extra,hashes=hashes,lines=lines)
    moved=[list(row) for row in db.execute("""select distinct a.snap,b.snap,m.src,m.dst,hex(m.sha),m.bytes
        from moved m join sources a on m.run=a.run and a.side='a' join sources b on m.run=b.run and b.side='b'
        join snapshots x on x.id=a.snap join snapshots y on y.id=b.snap where x.hidden=0 and y.hidden=0 order by m.src""")]
    files=[]
    for path,parts in sorted(tracked_files(db,data,stop).items()):
        sample=[parts.get(v['pool']) for v in versions]
        files.append([path,sample])
        if len(sample)>1 and sample[-1] and sample[-2] and sample[-1]!=sample[-2]:alerts+=1
    return dict(files=files,moved=moved,versions=versions,rows=rows,entries=entries,details=details,flags=flags,copies=copies,alerts=alerts,
        storage=vault.stats(db),size=(data/vault.NAME).stat().st_size)

def write(data,stop=None,progress=lambda t:None):
    stop=stop or threading.Event()
    with vault.connect(data) as db:
        db.execute('begin')
        result=series(db,data,stop,progress)
        engine.check(stop)
        db.commit()
    engine.check(stop)
    progress('Compressing offline timeline')
    raw=json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    encoded=base64.b64encode(gzip.compress(raw,compresslevel=3,mtime=0)).decode()
    template=Path(__file__).with_name('timeline.html').read_text('utf-8-sig')
    path=data/FILE
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        draft=Path(tmp)/FILE
        draft.write_text(branding.report_html(template).replace('__HISTORY__',encoded),'utf8')
        engine.check(stop)
        draft.replace(path)
    return path,result['alerts']
