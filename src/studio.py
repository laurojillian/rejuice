"""Read-only research packet and self-contained local export studio."""
import base64,gzip,hashlib,io,json,re,sqlite3,tempfile
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import balance,branding,blueprints,engine,insights,keychanges,loot,patchintel,previews,vault

FILE='Export-Studio.html'
VERSION='0.9.2'
CHANNELS={
    'Targeted Loot':r'ltdrp.target|targetedloot','Open World':r'open.world','Dark Zone':r'dark.zone|\bdz\b',
    'Cache':r'cache','Season':r'season','Vendor':r'vendor','Project':r'project','Bounty':r'bounty|bnt_',
    'Mission':r'mission','Raid':r'raid','Incursion':r'incursion','Escalation':r'escalation','Descent':r'descent',
    'NPC':r'\bnpc\b'}
PATTERNS={k:re.compile(v,re.I) for k,v in CHANNELS.items()}

def source_index(graph):
    """Report tag matches as research leads, never as guaranteed drops."""
    sources=defaultdict(set)
    incoming=defaultdict(set)
    for src,_,kind,dst,desc in graph['links']:
        if kind!='myCraftedItem':incoming[dst].add(src)
    nodes=graph['nodes']
    for dst,keys in incoming.items():
        for key in keys:
            cat=nodes[key]['cat']
            if cat in PATTERNS:sources[dst].add(cat)
    for key,table in graph['tables'].items():
        context=nodes[key]['path']+' '+' '.join(g['name'] for g in table['groups'])
        labels={k for k,p in PATTERNS.items() if p.search(context)}
        labels.update(sources[key])
        for owner in incoming[key]:labels.update(sources[owner])
        for slot in table['slots']:
            for target in slot['items']:
                if target not in graph['audits'].get(key,{}).get('blocked',[]):
                    sources[target].update(labels)
    return sources

def history(folder):
    file=Path(folder).parent/vault.NAME
    if not file.exists():return {},[]
    with closing(sqlite3.connect(vault.plain(file).resolve().as_uri()+'?mode=ro',uri=True)) as v:
        v.row_factory=sqlite3.Row
        versions=vault.snapshots(v)
        seen={}
        for i,s in enumerate(versions):
            for k, in v.execute('select k from objects o join members m on m.obj=o.id where m.pool=?',(s['pool'],)):
                seen.setdefault(k,i)
        return seen,[[v['label'],v['season']] for v in versions]

def image(raw,roots,side,obj,icons):
    if not (obj.get('sprite') or obj.get('icon') or obj['category'] in previews.VISUALS):return ''
    from PIL import Image
    try:
        pic,_=previews.preview(raw,roots[side],side,obj,320)
        if pic is None:return ''
        out=io.BytesIO()
        pic.save(out,format='PNG')
        data=out.getvalue()
        key=hashlib.sha256(data).hexdigest()[:24]
        if key not in icons:icons[key]='data:image/png;base64,'+base64.b64encode(data).decode('ascii')
        return key
    except (OSError,ValueError,Image.DecompressionBombError,OverflowError,KeyError):return ''

def template_for(obj,category):
    if obj['typ']=='WeaponItem' or category=='Weapon':return 'Weapon'
    if category in ('Gear Set','Brand Set'):return 'Gear set'
    if category in ('Cosmetic','Outfit'):return 'Cosmetic'
    if category in ('Exotic','Schematic','Blueprint','Talent'):return category
    return 'Definition'

def collect(folder,db,raw,stop,progress=lambda t:None):
    progress('Reading patch changes')
    patch=patchintel.collect(db,raw,stop)
    roots={s:Path(json.loads(raw.execute('select val from meta where key=?',(s,)).fetchone()[0])[0]) for s in 'ab'}
    records={e['key']:e for e in patch['entries']}
    seen,versions=history(folder)
    icons={};extras=[]
    blueprints.ensure(db)
    # Use the current side for source leads. A-only entries need their original side.
    facts={}
    for s in 'ba':
        if s=='a' and not any(e['status']=='A only' for e in records.values()):continue
        g=loot.graph(db,raw,s,stop,progress)
        sources=source_index(g)
        for k,n in g['nodes'].items():
            if k in facts:continue
            fact={}
            if n.get('caption'):fact['caption']=n['caption']
            if n.get('tags'):fact['tags']=list(n['tags'])
            if n.get('info',{}).get('acquisition'):
                fact['origins']=[a['title'] for a in n['info']['acquisition']]
                for t in fact['origins']:
                    sources[k].update(name for name,p in PATTERNS.items() if p.search(t))
            if n.get('hints'):fact['hints']=[v[-1] for v in n['hints']]
            for line,t in n.get('fields',[]):
                if t.startswith('myMinExpertise '):fact['expertise']=loot.val(t)
                if t.startswith('myLayoutType '):fact['layout']=loot.val(t)
            if sources.get(k):fact['source']=sorted(sources[k])
            facts[k]=fact
        del g
    owners=defaultdict(list)
    for e in records.values():
        for l in e['links']:
            if l['both'] and e['category'] in ('Exotic','Gear Set','Brand Set','Named Item'):
                owners[l['key']].append(e['name'])
    progress('Indexing search terms and original icons')
    for i,(k,payload) in enumerate(db.execute('select k,payload from objects')):
        engine.check(stop)
        if i%10000==0:progress(f'Research catalog · {i:,} definitions')
        record=json.loads(payload)
        side='b' if record['b'] else 'a'
        o=record[side]
        fact=facts.get(k,{})
        if k in seen:fact['seen']=seen[k]
        cat=blueprints.set_type(o) or o['category']
        fam=template_for(o,cat)
        if fam!='Definition':fact['family']=fam
        if k not in records:
            extras.append([k,o['name'],cat,o['path'],fact or None])
            continue
        e=records[k]
        e.update(fact)
        e['internal']=o['internal']
        if e['evidenceCount']>len(e['evidence']) or e['status']=='Presentation only':
            diff=keychanges.explain(db,raw,record)
            e['evidence']=[dict(label=v['label'],field=v['field'],a=keychanges.display(v,'a'),b=keychanges.display(v,'b')) for v in diff['changes']]
            e['evidenceCount']=len(e['evidence'])
        if e['status']=='Moved' and not e['evidence']:
            e['evidence']=[dict(label='Location',field='path',a=[record['a']['path'],''],b=[record['b']['path'],''])]
            e['evidenceCount']=1
        e['icon']=image(raw,roots,side,o,icons)
        if cat=='Talent':
            context=balance.CONTEXT.get(o['uid'])
            if context:e['caption']=context[0]
            elif len(set(owners[k]))==1:e['caption']=owners[k][0]
        if e['category']=='Blueprint':
            e['name']=blueprints.title(o,blueprints.evidence(db,k)[1].get(side,{}))
        # Bind the readable summary only to the verified talent UID and its actual fields.
        if o['uid']=='19373B006A7ACFB10003947EBEE22443':
            e['family']='Exotic'
            e['caption']=e.get('caption','Exotic gloves')
            e['trigger']='On reload'
        if e['status'] in ('A only','B only'):
            e['impact']['text']=('Only recorded in the later export. In-game availability is unconfirmed.' if side=='b'
                else 'Only recorded in the earlier export. This does not confirm removal from the game.')
        for f in e['fields']:f['owner']=e['name']
    for e in records.values():
        linked=[]
        evidence=[]
        for ref in e['links']:
            target=records.get(ref['key'])
            if target and ref['both']:
                linked.extend(dict(f,via=target['name']) for f in target['fields'] if f['changed'] and not f.get('via'))
                if e['status']=='Linked changes':
                    evidence.extend(dict(f,via=target['name']) for f in target['evidence'] if not f.get('via'))
        if evidence:
            e['evidence'].extend(evidence)
            e['evidenceCount']=len(e['evidence'])
            e['impact']['text']='Linked change in '+', '.join(dict.fromkeys(f['via'] for f in evidence))+'. The item’s own values may be unchanged.'
        if linked:
            e['fields'].extend(linked)
            if e['status']=='Linked changes':
                e['impact']['text']='Linked change in '+', '.join(dict.fromkeys(f['via'] for f in linked))+'. Check the linked values before combining effects.'
    return dict(version=VERSION,labels=patch['labels'],entries=patch['entries'],extra=extras,icons=icons,versions=versions)

def write(folder,db,raw,stop,selected='',progress=lambda t:None):
    folder=Path(folder)
    packet=collect(folder,db,raw,stop,progress)
    packet['selected']=selected
    engine.check(stop)
    progress('Preparing offline studio')
    encoded=base64.b64encode(gzip.compress(json.dumps(packet,separators=(',',':'),ensure_ascii=False).encode(),compresslevel=3,mtime=0)).decode()
    source=Path(__file__).parent
    template=(source/'studio.html').read_text('utf-8-sig')
    script='\n'.join((source/name).read_text('utf-8-sig') for name in ('studio_files.js','studio_cards.js','studio.js'))
    page=branding.report_html(template).replace('__SCRIPT__',script).replace('__PACKET__',encoded).replace('__BRAND_PNG__',branding.uri('Logo-DarkBG.png'))
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        draft=Path(temp)/FILE
        draft.write_text(page,'utf8')
        engine.check(stop)
        draft.replace(folder/FILE)
    return folder/FILE
