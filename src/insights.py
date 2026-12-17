"""Independent per-comparison semantic index. The original scan remains read-only."""
from pathlib import Path
from contextlib import closing
import json,sqlite3,threading,os,tempfile,time
from collections import Counter,defaultdict
from engine import check,STATES
import linked,blueprints
from lookup import connection,direct
from definitions import describe,analyze,CORE
SCHEMA='0.3.1-en'
NAME='Analysis-0.3.1.sqlite3'
dump=lambda value:json.dumps(value,ensure_ascii=False,separators=(',',':'))

def metadata(db):
    data=json.loads(db.execute("SELECT val FROM meta WHERE key='info'").fetchone()[0])
    data['states']=list(STATES)
    return data

def base_ready(folder,require_links=False):
    folder=Path(folder).resolve()
    cache=folder/NAME
    if not cache.is_file():return False
    try:
        with closing(sqlite3.connect(cache.as_uri()+'?mode=ro',uri=True)) as db:
            version,summary=db.execute('select version,summary from about').fetchone()
            if version!=SCHEMA:return False
            with connection(folder/'Index.sqlite3',threading.Event()) as raw:
                run=json.loads(summary)['run']
                return run==metadata(raw)['id'] and (not require_links or linked.load(folder/linked.NAME,run) is not None)
    except (sqlite3.Error,TypeError,KeyError,ValueError):return False

def ready(folder):
    return base_ready(folder,True)

def build(folder,stop=None,progress=lambda n,t:None):
    folder=Path(folder).resolve()
    stop=stop or threading.Event()
    check(stop)
    if not base_ready(folder):
        build_base(folder,stop,progress)
    progress(95,'Checking linked definitions')
    check(stop)
    with closing(sqlite3.connect((folder/NAME).as_uri()+'?mode=ro',uri=True)) as db,connection(folder/'Index.sqlite3',stop) as raw:
        summary=json.loads(db.execute('select summary from about').fetchone()[0])
        records=linked.build(db,raw,stop,progress)
    check(stop)
    with tempfile.TemporaryDirectory(prefix='.links-',dir=folder) as temp:
        path=Path(temp)/linked.NAME
        path.write_text(dump(dict(version=linked.VERSION,run=summary['run'],links=records)),'utf8')
        check(stop)
        os.replace(path,folder/linked.NAME)
    progress(99,'Preparing Patch Intelligence')
    import patchintel
    patchintel.write(folder,stop)
    progress(100,'Analysis ready')
    return dict(summary,linked=len(records))

def build_base(folder,stop=None,progress=lambda n,t:None):
    folder=Path(folder).resolve()
    stop=stop or threading.Event()
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.analysis-',dir=folder) as temp:
        path=Path(temp)/NAME
        with connection(folder/'Index.sqlite3',stop) as raw,closing(sqlite3.connect(path)) as db:
            db.executescript('''pragma journal_mode=off;pragma synchronous=off;pragma cache_size=-64000;
                create table about(version text,summary text);
                create table objects(k text primary key,name text,category text,status text,tags text,
                 channels text,find text,payload text);
                create table locations(side integer,path text,uid text,k text,primary key(side,path));
                create table edges(side integer,source text,kind text,target text,line integer);
                create table series(label text,k text);
                create table groups(ext text, state integer,total integer);
                ''')
            progress(1,'Grouping files')
            meta=metadata(raw)
            db.executemany('insert into groups values(?,?,?)',raw.execute(
                'select ext,state,count(*) from files where state!=0 group by ext,state'))
            from definition_cache import collect
            with collect(folder,raw,db,stop,progress,meta['id']) as (total,unique,groups):
                tags=Counter();series=Counter();classes=Counter();fields=Counter()
                for idx,(k,(a,b)) in enumerate(groups):
                    check(stop)
                    if idx%500==0:progress(65+28*idx/max(1,total),f'Comparing objects · {idx:,} / {total:,}')
                    diff=a and b and a['sha']!=b['sha']
                    result=analyze(a,b,direct(raw,a['doc']) if diff else '',direct(raw,b['doc']) if diff else '')
                    # Same path with different identifiers or an unreadable counterpart is never a confirmed deletion.
                    if not a or not b:
                        loc=(b or a)['path']
                        other=raw.execute('select kind from '+('a' if b else 'b')+' where path=?',(loc,)).fetchone()
                        if other:
                            result['notes'].append('The other side has a different UID or format. Check the path.')
                            result['tags'].append('Review')
                    tag=list(dict.fromkeys(result['tags']))
                    o=b or a
                    if not a:status='B only'
                    elif not b:status='A only'
                    elif 'Numeric changes' in tag:status='Numeric changes'
                    elif 'Moved' in tag:status='Moved'
                    elif 'Unchanged' in tag:status='Unchanged'
                    elif set(tag)-{'Review'}=={'Presentation'}:status='Presentation only'
                    elif set(tag)-{'Review'}=={'New flag'}:status='Flag only'
                    elif 'Format' in tag:status='Format'
                    else:status='Other change'
                    tags[status]+=1
                    if status=='B only':classes[o['category']]+=1
                    if 'Review' in tag:tags['Notes']+=1
                    if 'Balance' in tag:tags['Balance']+=1
                    channels=set()
                    for change in result['changes']:
                        channel=change['channel']
                        fields[channel]+=1
                        channels.add(channel)
                    for label in result['series']:
                        db.execute('insert into series values(?,?)',(label,k))
                        series[label]+=1
                    find=' '.join(str(v) for side in (a,b) if side for v in (side['name'],side['internal'],side['category'],side['typ'],side['uid'],side['path'],side['quality']))
                    find+=' '+' '.join(c['field']+' '+c['label'] for c in result['changes'])
                    db.execute('insert into objects values(?,?,?,?,?,?,?,?)',(k,o['name'],o['category'],status,'|'.join(tag),
                        '|'.join(sorted(channels)),find.casefold(),dump(dict(a=a,b=b,**result))))
            progress(94,'Building reference index')
            db.executescript('''create index uid_lookup on locations(uid,side);
                create index key_lookup on locations(k);
                create index path_lookup on locations(path collate nocase,side);
                create index incoming on edges(target,side);
                create index outgoing on edges(source,side);
                create index stat on objects(status,category);
                create index byseries on series(label);
            ''')
            summary=dict(run=meta['id'],objects=total,counts=tags,new=classes,fields=fields,
                         series=series,edges=db.execute('select count(*) from edges').fetchone()[0],
                         definitions=unique,seconds=round(time.monotonic()-start,2))
            db.execute('insert into about values(?,?)',(SCHEMA,dump(summary)))
            db.commit()
            if db.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('Invalid analysis index')
            check(stop)
        if not base_ready(folder):os.replace(path,folder/NAME)
        try:(folder/'.definitions.sqlite3').unlink(missing_ok=True)
        except OSError:pass
    return summary

def open_cache(folder):
    db=sqlite3.connect((Path(folder).resolve()/NAME).as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    run=json.loads(db.execute('select summary from about').fetchone()[0])['run']
    linked.attach(db,linked.load(Path(folder)/linked.NAME,run) or {})
    return db

def item(db,key):
    r=db.execute('select payload from objects where k=?',(key,)).fetchone()
    if not r:return None
    data=json.loads(r[0])
    if (data['b'] or data['a'])['category']=='Blueprint':
        data['displayName'],data['blueprint']=blueprints.evidence(db,key)
    row=db.execute('select payload from linked where k=?',(key,)).fetchone()
    if row:
        data['linked']=json.loads(row[0])
        data['tags']=['Source unchanged' if t=='Unchanged' else t for t in data['tags']]+['Linked changes']
    return data

def relations(db,key,include=False):
    """Directed, version-specific UID references. Includes are shown only on demand."""
    graph={}
    for side,path,uid,_ in db.execute('select * from locations where k=?',(key,)):
        def add(direction,k,name,kind,line):
            if k==key:return
            identity=(direction,k,kind)
            node=graph.setdefault(identity,dict(direction=direction,k=k,name=name,kind=kind,lines=[None,None]))
            if not node['lines'][side]:node['lines'][side]=line
        targets=[(path.lower(),'include')] if include else []
        if uid:targets.append((uid,'uid'))
        for target,style in targets:
            for k,name,kind,line in db.execute('''select l.k,o.name,e.kind,e.line from edges e
                join locations l on l.path=e.source and l.side=e.side join objects o on o.k=l.k
                where e.target=? and e.side=?''',(target,side)):
                if style=='uid' and key.startswith('p:'):continue
                add('in',k,name,kind,line)
        for kind,target,line in db.execute('select kind,target,line from edges where source=? and side=?',(path,side)):
            if kind=='include' and not include:continue
            cond='l.path=? collate nocase' if kind=='include' else 'l.uid=?'
            links=db.execute(f'''select l.k,o.name from locations l join objects o on l.k=o.k
                 where {cond} and l.side=? limit 2''',(target,side)).fetchall()
            if len(links)==1:
                add('out',*links[0],kind,line)
            else:
                hint='ambiguous' if links else 'unresolved'
                add('out','?:'+target,target.split('/')[-1],kind+' · '+hint,line)
    obj=item(db,key)
    for link in (obj or {}).get('linked',[]):
        for s,path in link['paths'].items():
            if len(path)<2:continue
            side='ab'.index(s)
            if path[0]['field']=='myPreattachedMods':
                missing=('out','?:'+path[0]['value'],'myPreattachedMods · unresolved')
                if missing in graph:
                    graph[missing]['lines'][side]=None
                    if not any(graph[missing]['lines']):del graph[missing]
            add('out',link['k'],link['name'],'Linked · '+' → '.join(p['field'] for p in path),path[0]['line'])
    return sorted(graph.values(),key=lambda g:(g['direction'],g['kind']=='include',g['k'].startswith('?:'),g['name']))
