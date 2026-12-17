"""Saved observations live outside of immutable A/B reports."""
import json,sqlite3
from pathlib import Path
import insights,blueprints
from lookup import direct
import segments
from threading import Event
from engine import STATES

def watchdb(data):
    db=sqlite3.connect(data/'Watchlist.sqlite3')
    db.execute("""CREATE TABLE IF NOT EXISTS watch(k TEXT PRIMARY KEY, title TEXT, path TEXT, needle TEXT, note TEXT)""")
    db.commit()
    return db

def save(w,k,r,needle='',note=''):
    o=r['b'] or r['a']
    with w:w.execute('INSERT OR REPLACE INTO watch VALUES(?,?,?,?,?)',(k,o['name'],o['path'],needle.strip(),note.strip()))

def remove(w,k):
    with w:w.execute('DELETE FROM watch WHERE k=?',(k,))

def file_item(raw,path):
    sides=[]
    for side in 'ab':
        v=raw.execute(f'SELECT size,doc,sha,kind,error FROM {side} WHERE path=?',(path,)).fetchone()
        sides.append(None if v is None else dict(path=path,name=Path(path).name,category='File',typ=v[3],
            sha=v[2].hex() if v[2] else '',doc=v[1],uid='',sprite=None,icon='',error=v[4],size=v[0]))
    a,b=sides
    if not a and not b:return None
    status='Unknown' if any(s and s.get('error') for s in sides) else 'A only' if not b else 'B only' if not a else 'Unchanged' if a['sha']==b['sha'] else 'Changed'
    return dict(a=a,b=b,tags=[status],changes=[],notes=[],series=[])

def find_key(db,path):
    r=db.execute('SELECT k FROM locations WHERE path=? ORDER BY side DESC LIMIT 1',(path,)).fetchone()
    return r[0] if r else 'f:'+path

def get(db,raw,key):
    if key.startswith('f:'):return file_item(raw,key[2:])
    return insights.item(db,key)

def outcome(raw,r,needle):
    if not r:return 'Not recorded'
    if not needle:
        if 'Unknown' in r['tags']:return 'Unknown'
        if 'Numeric changes' in r['tags']:return 'Numeric changes'
        if r.get('linked'):return 'Linked changes'
        if r['notes']:return 'Review'
        if not r['a'] or not r['b']:return 'A only' if r['a'] else 'B only'
        if 'Moved' in r['tags']:return 'Moved'
        return 'Unchanged' if r['a']['sha']==r['b']['sha'] else 'Changed'
    vals={}
    def contains(obj):
        if not obj or not obj.get('doc'):return '?'
        doc=obj['doc']
        if doc not in vals:
            size=raw.execute("select length(body) from docs where id=?",(doc,)).fetchone()[0]
            vals[doc]=(needle.casefold() in direct(raw,doc).casefold() if size else segments.contains(raw,doc,needle.casefold(),Event()))
        return 'yes' if vals[doc] else 'no'
    return ' → '.join(contains(r[s]) for s in 'ab')

def entries(db,raw,w):
    for k,title,path,needle,note in w.execute('SELECT * FROM watch ORDER BY title COLLATE NOCASE'):
        r=get(db,raw,k)
        status=outcome(raw,r,needle)
        yield dict(k=k,name=title,category=needle or 'Watchlist',status=status,note=note,path=path)

def series(db):
    return db.execute('select label,count(*) from series group by label having count(*)>1 order by count(*) desc').fetchall()

def where(mode,category='',channel='',term='',batch='',fields=False):
    sql=[];args=[]
    if mode=='Balance':
        sql.append("((tags like '%Balance%' AND category IN ('Schematic','Gear Set','Brand Set','Talent','Exotic','Named Item','Item','Talent rule','Skill tier','Modifier')) OR k IN (select k from linked where balance))")
    elif mode=='Linked changes':sql.append('k in (select k from linked)')
    elif mode=='Unchanged':sql.append("status='Unchanged' and k not in (select k from linked)")
    elif mode=='Review':sql.append("tags like '%Review%'")
    elif mode=='Recurring flags':
        if batch:
            sql.append('k in (select k from series where label=?)')
            args.append(batch)
        else:sql.append('k in (select k from series where label in (select label from series group by label having count(*)>1))')
    elif mode=='Changes':sql.append("(status not in ('Unchanged','B only','A only') or k in (select k from linked))")
    elif mode=='Key changes':sql.append("(status in ('Other change','Numeric changes','Moved') or k in (select k from linked where balance)) AND category NOT IN ('Cosmetic','Outfit')")
    elif mode=='Presentation only':sql.append("status='Presentation only'")
    elif mode=='New':sql.append("status='B only'")
    elif mode!='All':
        sql.append('status=?')
        args.append(mode)
    for name,value in [('category',category),('channels',channel),('find',term.casefold().strip())]:
        if value:
            if name=='category':
                sql.append('category=?')
                args.append(value)
            elif name=='find' and category in ('','Blueprint'):
                sql.append('(instr(find,?)>0 or k in (select k from linked where instr(find,?)>0) or k in (select k from blueprint_info where instr(find,?)>0))')
                args.extend([value,value,value])
            else:
                sql.append(f'(instr({name},?)>0 or k in (select k from linked where instr({name},?)>0))')
                args.extend([value,value])
            if name=='find' and category in ('','NPC') and 'i' in value:
                sql[-1]="("+sql[-1]+" or (category='NPC' and instr(replace(lower(name),'í','i'),?)>0))"
                args.append(value)
            if name=='find' and fields:
                sql[-1]='('+sql[-1]+' or k in (select k from field_diff where instr(find,?)>0))'
                args.append(value)
    return (' WHERE '+' AND '.join(sql) if sql else ''),args

def objects(db,mode,category='',channel='',term='',batch='',offset=0,limit=150):
    if category=='Blueprint' or (not category and term.strip()):blueprints.ensure(db)
    fields=mode in ('Key changes','Other change') and bool(db.execute(
        "select 1 from sqlite_temp_master where name='field_diff'").fetchone())
    clause,args=where(mode,category,channel,term,batch,fields)
    count=db.execute('SELECT count(*) FROM objects'+clause,args).fetchone()[0]
    order="CASE category WHEN 'Talent' THEN 0 WHEN 'Named Item' THEN 1 WHEN 'Gear Set' THEN 2 WHEN 'Exotic' THEN 3 WHEN 'Schematic' THEN 4 WHEN 'Blueprint' THEN 5 ELSE 6 END,name COLLATE NOCASE,k"
    if category=='Blueprint':
        order="(select caption from blueprint_info where k=objects.k) collate nocase, (select title from blueprint_info where k=objects.k) collate nocase,k"
    rows=db.execute("SELECT k,name,category,case when k in (select k from linked) and status='Unchanged' then 'Linked changes' else status end as status FROM objects"+clause+
      " ORDER BY "+order+" LIMIT ? OFFSET ?",args+[limit,offset])
    results=[dict(r) for r in rows]
    if fields:
        for row in results:
            if row['status']=='Other change':
                hit=db.execute('select finding from field_diff where k=?',(row['k'],)).fetchone()
                if hit:row['finding']=hit[0]
    blueprints.annotate(db,results)
    return count,results

def buckets(db):
    return [dict(ext=r[0],modified=r[1],only_a=r[2],only_b=r[3],error=r[4]) for r in db.execute('''
      select ext,sum(case when state=1 then total else 0 end),sum(case when state=2 then total else 0 end),
          sum(case when state=3 then total else 0 end),sum(case when state=4 then total else 0 end)
          from groups group by ext order by sum(total) desc''')]


def timeline(data,k,needle):
    """Use only previously completed analysis snapshots; never trigger another scan."""
    from contextlib import closing
    from engine import history
    from lookup import connection
    rows=[]
    for run in history(data):
        if run['profile']!='Game Files':continue
        folder=data/run['id']
        labels=' → '.join(json.loads(run['labels']))
        result='Not analyzed yet'
        try:
            if insights.ready(folder):
                with closing(insights.open_cache(folder)) as db,connection(folder/'Index.sqlite3',Event()) as raw:
                    result=outcome(raw,get(db,raw,k),needle)
        except (sqlite3.Error,OSError):result='Unreadable'
        rows.append((run['created'][:16].replace('T',' '),labels,result))
    return rows
