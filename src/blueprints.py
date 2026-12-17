"""Blueprint labels derived from the exact crafted item on each side of a .rejuice scan."""
from branding import report_html
from collections import defaultdict
import json
import acquisition
from pathlib import PurePosixPath


def set_type(obj):
    """Brand bonus definitions also use the GearSet root in Hunter exports."""
    path=PurePosixPath(obj['path'])
    if path.suffix.lower()=='.mgearset':
        if path.stem.lower().startswith('gear_brand_set_') or obj['internal'].lower().startswith('gear_brand_set_'):
            return 'Brand Set'
        return 'Gear Set'
    if obj['category']=='Gear set brand':return 'Gear Set'
    if obj['category']=='Brand Set':return 'Brand Set'
    return ''


def reference(k,obj,line):
    return dict(k=k,name=obj['name'],uid=obj['uid'],path=obj['path'],line=line)


def targets(db,side,path,field):
    # A missing or ambiguous target must not turn a second candidate into a unique match.
    return db.execute("""select e.target,min(e.line),l.k,o.payload from edges e
        left join locations l on l.side=e.side and l.uid=e.target
        left join objects o on o.k=l.k
        where e.source=? and e.side=? and e.kind=? group by e.target,l.k""",
        (path,side,field)).fetchall()


def unique(rows,side):
    if len(rows)!=1:return None
    uid,line,key,payload=rows[0]
    if not key or key!='u:'+uid:return None
    obj=json.loads(payload)['ab'[side]]
    if not obj or obj['uid']!=uid:return None
    return key,obj,line


def memberships(db):
    result=defaultdict(dict)
    for k,payload in db.execute("select k,payload from objects where category in ('Gear Set','Brand Set')"):
        record=json.loads(payload)
        for side,s in enumerate('ab'):
            obj=record[s]
            if not obj or not obj['path'].lower().endswith('.mgearset'):continue
            for uid,line in db.execute("""select target,min(line) from edges where source=? and side=?
                                         and kind in ('Item','ArmorItem') group by target""",(obj['path'],side)):
                result[side,uid][k]=dict(reference(k,obj,line),type=set_type(obj),via='membership')
    return result


def resolve(db,members,side,recipe):
    refs=targets(db,side,recipe['path'],'myCraftedItem')
    hit=unique(refs,side)
    if not hit:
        return {'review':'Crafted item missing or ambiguous.'} if refs else {}
    key,obj,line=hit
    result=dict(item=dict(reference(key,obj,line),category=obj['category'],type=obj['typ']))
    if obj['typ']!='ArmorItem':return result
    matches=members.get((side,obj['uid']),{})
    if len(matches)>1:
        result['review']='Multiple set definitions list this item.'
    elif matches:
        # Membership identifies the gameplay set. A GearBrand record can carry an older display name.
        member=next(iter(matches.values()))
        if member['k'].startswith('u:'):
            result['set']=member
        else:
            result['review']='Set identifier missing or ambiguous.'
    else:
        brand=targets(db,side,obj['path'],'myGearBrand')
        ref=unique(brand,side)
        if ref and set_type(ref[1]):
            k,group,n=ref
            result['set']=dict(reference(k,group,n),type=set_type(group),via='myGearBrand')
        elif brand:
            result['review']='Gear brand missing or ambiguous.'
    return result


def title(obj,info):
    name=obj['name']
    # Preserve localized recipe titles, including explicit Reconfigure labels.
    if name==obj['internal'] and info.get('item'):
        result=info['item']['name']
        if result and not result.lower().startswith(('player_','blueprint_')):
            return result+' Blueprint'
    return name


def caption(info):
    group=info.get('set')
    if group:return group['type']+' · '+group['name']
    if info.get('review'):return 'Review set link' if info.get('item') else 'Review item link'
    result=info.get('item')
    if not result:return ''
    kind={'ArmorItem':'Gear','WeaponItem':'Weapon','WeaponModifierItem':'Mod','ResourceItem':'Resource',
          'BundleItem':'Bundle','RewardGivingItem':'Reward'}.get(result['type'],'Item')
    prefix={'Named Item':'Named ','Exotic':'Exotic '}.get(result['category'],'')
    return prefix+kind


def ensure(db):
    """Small temporary search index. No writes to the original comparison or analysis files."""
    if db.execute("select 1 from sqlite_temp_master where name='blueprint_info'").fetchone():return
    members=memberships(db)
    sources=acquisition.index(db)
    rows=[]
    for key,payload in db.execute("select k,payload from objects where category='Blueprint'"):
        record=json.loads(payload)
        info={}
        words=[]
        for side,s in enumerate('ab'):
            obj=record[s]
            if not obj:continue
            result=resolve(db,members,side,obj)
            routes=acquisition.verified(sources.get((side,obj['path']),[]),result)
            if routes:
                result['acquisition']=routes
                for route in routes:
                    words.extend([route['title'],route['basis']])
            info[s]=result
            words.extend([caption(result),title(obj,result)])
            for link in ('item','set'):
                if link in result:
                    words.extend([result[link]['name'],result[link]['uid'],result[link]['path']])
        current=info.get('b',info.get('a',{}))
        display=title(record['b'] or record['a'],current)
        summary=acquisition.short(current.get('acquisition',[]))
        rows.append((key,display,caption(current),summary,' '.join(words).casefold(),json.dumps(info,ensure_ascii=False)))
    db.execute('create temp table blueprint_info(k text primary key, title text, caption text, acquisition text, find text, payload text)')
    db.executemany('insert into blueprint_info values(?,?,?,?,?,?)',rows)
    db.commit()


def evidence(db,key):
    ensure(db)
    row=db.execute('select title,payload from blueprint_info where k=?',(key,)).fetchone()
    return row[0],json.loads(row[1])


def annotate(db,rows):
    for row in rows:
        if row['category']!='Blueprint':continue
        ensure(db)
        row['displayName'],row['caption'],row['acquisitionLabel']=db.execute('select title,caption,acquisition from blueprint_info where k=?',(row['k'],)).fetchone()


def write_sources(folder,db,labels,stop):
    """Standalone, script-free overview of all newly added blueprint sources."""
    from html import escape
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from engine import check
    ensure(db)
    rows=[]
    for title,group,payload in db.execute("""select i.title,i.caption,i.payload from blueprint_info i
            join objects o using(k) where o.status='B only' order by i.title collate nocase"""):
        check(stop)
        routes=json.loads(payload)['b'].get('acquisition',[])
        primary=routes[0] if routes else {}
        rows.append((primary.get('level',9999),title,group,routes))
    if not rows:raise ValueError('This comparison has no new blueprint definitions.')
    found=sum(bool(r[-1]) for r in rows)
    parts=['<header><!--REJUICE-MARK-->.rejuice　 /　 ANALYSIS</header><main><h1>New blueprint sources</h1>',
           '<p>'+escape(' → '.join(labels))+f'　·　Sources found for {found} of {len(rows)} blueprints</p>',
           '<p>Expand a row to check its evidence. Season levels refer to the reward track. Cache eligibility does not guarantee a specific recipe.</p>']
    for _,title,group,routes in sorted(rows,key=lambda row:row[0]):
        badge=''.join('<span class="'+r['kind']+'">'+escape(r['title'])+'</span>' for r in routes)
        parts.append('<details><summary><b>'+escape(title)+'<small>'+escape(group)+'</small></b><div>'+
                     (badge or 'Source unknown')+'</div></summary>')
        for r in routes:
            parts.append('<section><strong>'+escape(r['basis'])+'</strong>')
            if r.get('url'):
                parts.append('　<a target="_blank" rel="noopener noreferrer" href="'+escape(r['url'])+'">Atlas · '+escape(r['confirmed'])+' ↗</a>')
            parts.append('<p>'+escape(r['note'])+'</p>')
            for e in r['evidence']:
                parts.append('<code>'+escape(e['path'])+' · L'+str(e['line'])+'<br>'+escape(e['field'])+'</code>')
            parts.append('</section>')
        if not routes:parts.append('<section>No verified route found in this comparison.</section>')
        parts.append('</details>')
    parts.append('</main></html>')
    template=Path(__file__).with_name('blueprint_sources.html').read_text('utf-8-sig')
    path=Path(folder)/'Blueprint-Sources.html'
    with TemporaryDirectory(dir=folder) as temp:
        draft=Path(temp)/path.name
        draft.write_text(report_html(template+''.join(parts)),'utf8')
        check(stop)
        draft.replace(path)
    return path
