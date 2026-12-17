"""Resolve balance dependencies separately in each export. No changes to the scan."""
from collections import defaultdict, deque
from pathlib import Path
import json

from definitions import ROOT, REF
from engine import check
from lookup import direct

NAME = 'Balance-0.4.json'
VERSION = 3
CATEGORIES = ('Schematic','Gear Set','Brand Set','Talent','Exotic','Named Item',
              'Item','Talent rule','Skill tier','Modifier')
TRAVERSE = CATEGORIES + ('Item configuration','Skill script','Attribute','Gear set brand')
MAX_DEPTH = 5


def blocks(text, prefix):
    """Yield only complete top-level blocks with their own line numbers."""
    start = None
    depth = 0
    for line, raw in enumerate(text.splitlines(), 1):
        field = raw.strip()
        if depth == 0 and field.startswith(prefix+' '):
            start = (line, field)
            content = []
        elif field == '{':
            depth += 1
        elif field == '}':
            depth -= 1
            if depth < 0:
                return
            if depth == 0 and start:
                yield (*start, content)
                start = None
        elif depth and start:
            content.append((line,field))
        elif field:
            start = None


def aliases(db, raw, side, stop):
    """Resolve unique alias UID -> single internal item name -> unique definition."""
    names = defaultdict(list)
    for k, internal in db.execute(f"""select k, json_extract(payload,'$.{side}.internal')
        from objects where category in ('Exotic','Named Item','Item')
        and json_extract(payload,'$.{side}.path') like '%.mitem' """):
        names[internal].append(k)
    found = defaultdict(list)
    for path, doc in db.execute(f"""select path, json_extract(payload,'$.{side}.doc')
        from locations join objects using(k) where side=? and path like '%.mpreattachedmoddefinition'""",
        ('ab'.index(side),)):
        check(stop)
        for line, title, content in blocks(direct(raw,doc),'PreattachedModDefinition'):
            match = ROOT.match(title)
            if not match:
                continue
            entries = [(n,s.split()[-1].strip('"')) for n,s in content if s.startswith('string ')]
            result = None
            if len(entries)==1:
                n, name = entries[0]
                if len(names[name])==1 and names[name][0].startswith('u:'):
                    result = (names[name][0], dict(path=path,line=n,definition=line,field='myMods',value=name))
            found[match[3].upper()].append(result)
    return {uid:rows[0] for uid,rows in found.items() if len(rows)==1 and rows[0]}


def scoped_links(db, raw, side, stop):
    """Never fan out from a whole multi-entry item generation file."""
    for path,doc in db.execute(f"""select path,json_extract(payload,'$.{side}.doc')
        from locations join objects using(k) where side=? and path like '%.mitemgenerationconfigs'
        and exists(select 1 from edges where source=path and edges.side=locations.side
                   and kind='myPresetTalent')""",('ab'.index(side),)):
        check(stop)
        for _,_,content in blocks(direct(raw,doc),'ItemGenerationConfig'):
            refs = [(n,s.split()[0],s.split()[-1].upper()) for n,s in content
                    if s.startswith(('myItemGenerationConfigLink ','myPresetTalent '))
                    and REF.fullmatch(s.split()[-1])]
            links = [(n,uid) for n,field,uid in refs if field=='myItemGenerationConfigLink']
            if len(links)!=1:
                continue
            start, link = links[0]
            for n,field,uid in refs:
                if field=='myPresetTalent':
                    yield 'u:'+uid, 'u:'+link, dict(path=path,line=n,definition=start,field=field,value=uid)


def build(db,raw,stop,progress):
    # Work backwards from changed records. Each hop is backed by a side-specific declaration.
    marks = ','.join('?'*len(TRAVERSE))
    nodes = {k:(name,cat,status,tags,channels) for k,name,cat,status,tags,channels in db.execute(
        f"select k,name,category,status,tags,channels from objects where k like 'u:%' and category in ({marks})",TRAVERSE)}
    seeds = {k for k,(_,cat,state,tags,_) in nodes.items() if state in ('Numeric changes','Other change','A only','B only')}
    findings = defaultdict(dict)
    indirect = {k for k, in db.execute("""select k from objects where category in ('Item','Exotic','Named Item')
                  and json_extract(payload,'$.b.typ') in ('AppearanceItem','BundleItem')""")}
    lookup = []
    configurations = []
    for i,side in enumerate('ab'):
        check(stop)
        progress(96+i,'Resolving linked changes · '+side.upper())
        lookup.append(aliases(db,raw,side,stop))
        configurations.append([(child,parent,step) for child,parent,step in scoped_links(db,raw,side,stop)
                               if child in nodes and parent in nodes])
    # A preset can switch to another existing talent inside a shared config.
    a,b=({(child,parent) for child,parent,_ in entries} for entries in configurations)
    seeds.update(child for child,parent in a ^ b)
    # A reassigned alias is a link change even when both endpoint files are byte-identical.
    for uid in lookup[0].keys() & lookup[1].keys():
        if lookup[0][uid][0]!=lookup[1][uid][0]:
            seeds.update(row[uid][0] for row in lookup)
    for i,side in enumerate('ab'):
        check(stop)
        progress(98+i*.5,'Tracing item references · '+side.upper())
        extra = defaultdict(list)
        for child,parent,step in configurations[i]:
            extra[child].append((parent,[step]))
        for uid,(target,step) in lookup[i].items():
            for parent,path,n in db.execute("""select l.k,l.path,e.line from edges e join locations l
                on l.path=e.source and l.side=e.side where e.target=? and e.side=? and e.kind='myPreattachedMods'""",
                (uid,i)):
                extra[target].append((parent,[dict(path=path,line=n,field='myPreattachedMods',value=uid),step]))
        def parents(key):
            yield from extra.get(key,())
            for parent,path,kind,n in db.execute("""select l.k,l.path,e.kind,e.line from edges e
                join locations l on l.path=e.source and l.side=e.side where e.target=? and e.side=?
                and e.kind not in ('include','myPreattachedMods','myItemGenerationConfigLink')""",(key[2:],i)):
                yield parent,[dict(path=path,line=n,field=kind,value=key[2:])]
        for seed in sorted(seeds):
            check(stop)
            if seed not in nodes or nodes[seed][2]==('B only' if i==0 else 'A only'):
                continue
            seen = {seed}
            queue = deque([(seed,[])])
            while queue:
                child,tail = queue.popleft()
                for parent,steps in parents(child):
                    if parent in seen or parent not in nodes or len(steps)+len(tail)>MAX_DEPTH:
                        continue
                    seen.add(parent)
                    route = steps+tail
                    queue.append((parent,route))
                    if nodes[parent][1] not in CATEGORIES or nodes[parent][2] in ('A only','B only'):
                        continue
                    findings[parent].setdefault(seed,{})[side]=route
    records = {}
    for parent,children in findings.items():
        links = []
        for target,paths in children.items():
            name,cat,status,tags,channels = nodes[target]
            stable = len(paths)==2
            if stable and status=='Unchanged':
                continue
            numeric = stable and status=='Numeric changes'
            links.append(dict(k=target,name=name,category=cat,status=status,
                              channels=channels if numeric else '',balance=numeric and 'Balance' in tags and parent not in indirect,
                              paths=paths))
        if links:
            records[parent]=sorted(links,key=lambda x:(not x['balance'],x['name'],x['k']))
    return records


def load(path,run):
    try:
        info=json.loads(Path(path).read_text('utf8'))
        if info['version']==VERSION and info['run']==run and isinstance(info['links'],dict):
            return info['links']
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return None


def attach(db,records):
    """Small per-connection lookup. The 0.3.1 database stays read-only."""
    db.execute('create temp table linked(k text primary key, balance integer, channels text, find text, payload text)')
    for key,links in records.items():
        words=[]
        for link in links:
            words.extend([link['name'],link['k']])
            words.extend(step['path'] for route in link['paths'].values() for step in route)
            row=db.execute('select find from objects where k=?',(link['k'],)).fetchone()
            if row:
                words.append(row[0])
        db.execute('insert into linked values(?,?,?,?,?)',(key,any(x['balance'] for x in links),
                   '|'.join(x['channels'] for x in links),' '.join(words).casefold(),json.dumps(links)))
    db.commit()
