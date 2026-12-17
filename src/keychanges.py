"""Field evidence for Hunter records classified as Other change."""
from branding import report_html
from collections import Counter,defaultdict
import json,re,tempfile
from pathlib import Path,PurePosixPath
from lookup import direct
import engine,player_impact

SCHEMA='hunter/game system data/fruit/item/items.fruit'
NAMES={'ItemTag':'Item tag','myIsDestroyableFlag':'Can be destroyed','myIcon':'Direct icon',
       'myIconSprite':'Icon sprite','myUIName':'Display name','myItemTypeFile':'Reward item',
       'myDescription':'Description','myToolTipText':'Tooltip','myNPC':'NPC reference',
       'myLootTable':'Loot table','myLootItemList':'Loot item list','include':'File import',
       'mySupportsInfiniteDifficulty':'Infinite difficulty support','myFemaleVisualGearName':'Female gear visual',
       'myMaleVisualGearName':'Male gear visual','mySkinTexture':'Skin texture','mySourceText':'Source text'}
NAMES.update({'myMaxSelectableDifficulty':'Difficulty limit','mySeasonWrapperIconString':'Season icon',
       'myNumOfInteractionsToReset':'Reset count','myMutexLayersToEnableUIDs':'Mutex layers',
       'VanitySetCollection':'Outfit collection','myConditionalInputActions':'Input actions',
       'LivingWorldEncounter':'World encounter','MissionPrimeTargetClimaxData':'Prime target',
       'myNPCBossPropertyGrenadeType':'Boss property','myAudioVOEvents':'Voice events',
       'myNPCArchetype':'NPC archetype','myNPCFactions':'NPC factions',
       'GameScheduleManualEntry':'Schedule entry','GameScheduleEntryScheduledContent':'Scheduled content',
       'BountyEncounter':'Bounty encounter','myRequiredAmount':'Required amount'})
PRIORITY=['BountyEncounter','myRequiredAmount','myIsDestroyableFlag','myUIName','myNPC','myLootTable','myItemTypeFile','LootGroup',
          'ItemTag','myMaxSelectableDifficulty','MissionObjective','mySupportsInfiniteDifficulty','myIcon','myDescription']
SLOT=re.compile(r'^(?:"([^"]+)"|(\S+))\s+(.+)$')
LOCALIZED=re.compile(r"""(?:^|,\s*)text\s*=\s*(?:\\"(.*?)\\"|'(.*?)')\s*,\s*type""")
REF=re.compile(r'\s*<\s*uid=[\da-fA-F]{32}\s*>\s*')


def label(key):
    if key in NAMES:return NAMES[key]
    pretty=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',re.sub('^my(?=[A-Z])','',key)).replace('_',' ')
    return pretty[:1].upper()+pretty[1:]


def identity(header):
    m=re.match(r'^(\w+)\b.*?<\s*uid=([a-fA-F0-9]{32})\s*>',header)
    if m and m[2].strip('0'):return m[1]+' #'+m[2].upper()
    return header


def extract(text,normalize=False):
    rows=[(n,s.strip()) for n,s in enumerate(text.splitlines(),1) if s.strip()]
    stack=[]
    for i,(n,s) in enumerate(rows):
        if s=='{':
            if i:stack.append(identity(rows[i-1][1]) if normalize else rows[i-1][1])
        elif s=='}':
            if stack:stack.pop()
        else:yield tuple(stack),n,s,i+1<len(rows) and rows[i+1][1]=='{'


def readable(line):
    field,_,value=line.partition(' ')
    if field=='ItemTag':
        m=SLOT.match(value)
        if m:return m[3]
    if field.startswith('my'):
        m=LOCALIZED.search(value)
        if m:
            result=re.sub('<[^>]+>','',m[1] or m[2] or '').replace(r'\"','"').replace(r'\n',' ')
            return result or '(empty text)'
    if value=='""':return '(empty)'
    if value in ('TRUE','FALSE'):return value.title()
    out=REF.sub(' ',value).strip().removeprefix('= ').strip()
    out=re.sub(r'\s+[a-fA-F0-9]{32}$','',out)
    return (out or value or field).strip('"').replace('" : "', '  ←  ').replace('" = "', ' → ').replace('" = ', ' → ')


def unmatched(rows,opposite):
    left=defaultdict(list)
    for scope,n,line,header in rows:
        signature=scope,line,header
        if opposite[signature]:
            opposite[signature]-=1
            continue
        field,_,value=line.partition(' ')
        slot=identity(line) if header else line
        if not header:
            if field.startswith('my'):slot=''
            if field=='ItemTag' and (m:=SLOT.match(value)):slot=m[1] or m[2]
        left[scope,field,slot].append(dict(line=n,raw=line,value=readable(line)))
    return left


def compare(x,y):
    # Cancel exact occurrences first. Do not zip unrelated entries in repeated blocks.
    a,b=list(extract(x,True)),list(extract(y,True))
    def counts(rows):return Counter((scope,line,h) for scope,n,line,h in rows)
    def repeated(rows):
        return {key for key,v in Counter((scope,identity(s)) for scope,n,s,h in rows if h).items() if v>1}
    ambiguous=repeated(a)|repeated(b)
    left,right=unmatched(a,counts(b)),unmatched(b,counts(a))
    changes=[]
    for key in dict.fromkeys([*left,*right]):
        scope,field,slot=key
        old,new=left[key],right[key]
        def add(before,after):
            if before and after and before['value']==after['value']:
                for side in (before,after):side['value']=side['raw']
            changes.append(dict(field=field,label=label(field),context=' / '.join(scope),
                 op='Changed' if before and after else 'Removed' if before else 'Added',a=before,b=after))
        if len(old)==len(new)==1 and not any((scope[:i],s) in ambiguous for i,s in enumerate(scope)):
            add(old[0],new[0])
        else:
            for v in old:add(v,None)
            for v in new:add(None,v)
    if not changes:
        for old,new in zip(a,b):
            if old[2]!=new[2]:
                def pos(r):return dict(line=r[1],raw=r[2],value=r[2])
                changes.append(dict(field='order',label='First order difference',context='',op='Reordered',a=pos(old),b=pos(new)))
                break
    def order(c):
        k=c['field']
        return (PRIORITY.index(k) if k in PRIORITY else 100 if k=='include' else 60 if k.startswith('my') else 70,
                (c['b'] or c['a'])['line'])
    return sorted(changes,key=order)


def destroy_default(raw,side,obj,text):
    """Only apply the schema to one direct PrototypeLayout without an explicit parent."""
    if obj.get('typ')!='PrototypeLayout' or obj.get('roots')!=1:return
    if not re.search(r'^PrototypeLayout [^\r\n]+>[ \t\r]*$',text,re.M):return
    if re.search(r'^\s*myIsDestroyableFlag\b',text,re.M):return
    rows=raw.execute(f'select path,doc from {side} where path in (?,?)',(SCHEMA,'raw_files/'+SCHEMA)).fetchall()
    if len(rows)!=1 or not rows[0][1]:return
    path,doc=rows[0]
    schema=direct(raw,doc)
    parents=[i for i,l in enumerate(schema.splitlines(),1) if l.strip()=='class PrototypeLayout : Item']
    if len(parents)!=1:return
    matches=[]
    for scope,n,line,h in extract(schema):
        if len(scope)!=1:continue
        if scope[0]=='class PrototypeLayout : Item' and 'myIsDestroyableFlag' in line:return
        m=re.fullmatch(r'bool myIsDestroyableFlag (TRUE|FALSE)',line)
        if m and re.match(r'^class Item(?:\s*<|$)',scope[0]):matches.append((n,m[1]))
    if len(matches)==1:
        n,v=matches[0]
        return dict(path=path,line=n,inheritanceLine=parents[0],value=v,side=side)


def brand(db,side,text):
    matches=re.findall(r'^\s*myGearBrand [^\r\n]+ ([A-Fa-f0-9]{32})\s*$',text,re.M)
    if len(matches)!=1:return
    rows=db.execute('select o.payload from locations l join objects o using(k) where l.side=? and l.uid=? limit 2',
                    ('ab'.index(side),matches[0].upper())).fetchall()
    if len(rows)==1:
        obj=json.loads(rows[0][0])[side]
        if obj:return obj['uid'],obj['name']


def explain(db,raw,record):
    x,y=[direct(raw,record[s]['doc']) for s in 'ab']
    changes=compare(x,y)
    notes=[]
    brand_name=None
    fields={e['field'] for e in changes}
    if not changes:
        return dict(finding='Review source',summary='No distinct field was isolated. Compare the source files.',
                    changes=[],notes=[],playerImpact=player_impact.structural(raw,record,x,y,[]))
    if 'myIsDestroyableFlag' in fields:
        for change in changes:
            if change['field']!='myIsDestroyableFlag' or not change['context'].startswith('PrototypeLayout ') or ' / ' in change['context']:continue
            for s,t in zip('ab',(x,y)):
                if change[s]:continue
                origin=destroy_default(raw,s,record[s],t)
                if origin:
                    change['default']=origin
                    notes.append(f"{s.upper()} inherits the Item default ({origin['value']}). This is a configuration value, not a live test.")
    if 'myIcon' in fields and record['a'].get('sprite') and record['a']['sprite']==record['b'].get('sprite'):
        notes.append('The icon sprite reference is unchanged.')
    if 'ItemTag' in fields:
        for c in changes:
            if c['field']!='ItemTag' or not c['a'] or not c['b']:continue
            prev,curr=c['a']['value'],c['b']['value']
            if prev.startswith('Brand_') and curr=='Named_'+prev:
                pattern=r'^\s*ItemTag .+ '+re.escape(prev)+r'\s*$'
                before,after=[len(re.findall(pattern,t,re.M)) for t in (x,y)]
                if before>after and after:notes.append(f'{prev} remains on the item ({before} → {after} occurrences).')
                if all(re.search(r'^\s*myIsNamed TRUE\s*$',t,re.M) for t in (x,y)):
                    notes.append('The item was already marked as named in A.')
                first,last=brand(db,'a',x),brand(db,'b',y)
                if first and first==last:
                    brand_name=first[1]
                    notes.append('Brand unchanged · '+brand_name)
                break
    if record['b']['category']=='Schematic':
        levels=[re.findall(r'^\s*myMinExpertise (\d+)\s*$',t,re.M) for t in (x,y)]
        if len(levels[0])==1 and levels[0]==levels[1]:
            notes.append('The Expertise requirement remains '+levels[0][0]+'.')
    if any('Prometheus_DropRestricted' in (v or {}).get('value','') for c in changes for v in (c['a'],c['b'])):
        notes.append('A restriction tag alone does not establish a change to live drop eligibility.')
    first=changes[0]
    k=first['field']
    if k=='myIsDestroyableFlag':finding='Destroy flag'
    elif k=='myUIName':finding='Display name'
    elif k=='ItemTag':finding='Item tag'
    elif k=='LootGroup':finding='Loot groups'
    elif any(v and v['value'] in ('True','False') for v in (first['a'],first['b'])):finding='Flag'
    else:finding=first['label']
    if len(finding)>19:finding=finding[:18]+'…'
    if k=='myIsDestroyableFlag' and 'myIcon' in fields:finding='Flag + icon'
    def short(v):
        text=v['value']
        if '/' in text and ' ' not in text.split('/')[-1] and '.' in text.split('/')[-1]:text=PurePosixPath(text).name
        return text[:85]+'…' if len(text)>86 else text
    if k=='myIsDestroyableFlag' and first['b'] and first['b']['value']=='False':
        summary='B explicitly disables destruction.'
        if any(c['field']=='myIcon' and c['a'] and c['b'] and c['b']['value']=='(empty)' for c in changes):summary+=' The direct icon path was cleared.'
    elif k=='LootGroup':
        added=sum(c['field']==k and c['op']=='Added' for c in changes)
        removed=sum(c['field']==k and c['op']=='Removed' for c in changes)
        summary=f'Loot groups · {added} added, {removed} removed.'
    elif first['op']=='Changed':
        summary=first['label']+' · '+short(first['a'])+' → '+short(first['b'])
    else:
        summary=first['label']+' '+first['op'].lower()+' · '+short(first['b'] or first['a'])
    return dict(finding=finding,summary=summary,changes=changes,notes=notes,
                playerImpact=player_impact.structural(raw,record,x,y,changes,brand_name))


def display(c,side):
    if c[side]:
        return c[side]['value'],f"Line {c[side]['line']}"
    origin=c.get('default')
    if origin and origin['side']==side:
        return origin['value'].title()+' (inherited)',f"items.fruit · L{origin['line']}"
    return 'Not specified' if c['field'].startswith('my') else 'Not listed',''


def trail(c):
    parts=c['context'].split(' / ')
    if len(parts)>1:parts=parts[1:]
    return ' / '.join(re.sub(r' #[0-9A-F]{32}$','',s) for s in parts)


def prepare(db,raw,stop):
    """Build only on demand. A temporary table leaves saved indexes unmodified."""
    if db.execute("select 1 from sqlite_temp_master where name='field_diff'").fetchone():return
    rows=[]
    for k,data in db.execute("select k,payload from objects where status='Other change'"):
        engine.check(stop)
        result=explain(db,raw,json.loads(data))
        payload=json.dumps(result,ensure_ascii=False,separators=(',',':'))
        words=[result['playerImpact']['text'],result['summary'],result['finding'],*result['notes']]
        for c in result['changes']:
            words.extend([c['field'],c['label'],c['context']])
            words.extend(c[s]['raw'] for s in 'ab' if c[s])
        rows.append((k,result['finding'],' '.join(words).casefold(),payload))
    db.execute('create temp table field_diff(k text primary key,finding text,find text,payload text)')
    db.executemany('insert into field_diff values(?,?,?,?)',rows)
    db.commit()


def evidence(db,raw,key,record):
    if not record or not record.get('a') or not record.get('b') or record['changes']:return
    if db.execute("select 1 from sqlite_temp_master where name='field_diff'").fetchone():
        row=db.execute('select payload from field_diff where k=?',(key,)).fetchone()
        return json.loads(row[0]) if row else None
    if db.execute("select 1 from objects where k=? and status='Other change'",(key,)).fetchone():
        return explain(db,raw,record)


def write(folder,db,raw,labels,stop,selected):
    prepare(db,raw,stop)
    records=[]
    for k,name,category,data,diff in db.execute("""select o.k,o.name,o.category,o.payload,f.payload
            from objects o join field_diff f using(k) order by o.name collate nocase,o.k"""):
        engine.check(stop)
        r=json.loads(data)
        info=json.loads(diff)
        records.append(dict(name=name,category=category,paths=[r[s]['path'] for s in 'ab'],
            key=k,review=r.get('notes',[]),**info))
    if not records:raise ValueError('No structural changes in this comparison.')
    packet=json.dumps(dict(labels=labels,records=records,selected=selected),ensure_ascii=True,separators=(',',':'))
    page=Path(__file__).with_name('key_changes.html').read_text('utf-8-sig')
    path=Path(folder)/'Key-Changes.html'
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        draft=Path(temp)/path.name
        draft.write_text(report_html(page).replace('__DATA__',packet.replace('<',r'\u003c')),'utf8')
        engine.check(stop)
        draft.replace(path)
    return path
