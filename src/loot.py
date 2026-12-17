"""Read-only, snapshot-local loot graph. No live drop rate estimates."""
import base64,gzip,json,re,tempfile
from collections import defaultdict,Counter
from pathlib import Path,PurePosixPath
import acquisition as ac
import blueprints,engine,insights,lookup,reward_intel
from branding import report_html

FILE='Loot-Explorer.html'
CATS=('Schematic','Blueprint','Item','Named Item','Exotic','Cosmetic','Cache','Loot table','LootQualityChart',
      'Mission','Vendor','Reward','NPC','Bounty','MissionPrimeTargetClimaxData','TieredRewardSet','TieredReward')
ITEMS={'Schematic','Blueprint','Item','Named Item','Exotic','Cosmetic','Cache'}
REF=re.compile(r'\s=\s+(.+?)\s+([0-9a-f]{32})$',re.I)
EDGE=re.compile(r'^my(?:\w*LootTable|Table|Reward|CompletionReward|PrimaryBossLootTable|NormalReward|AlternateReward|DiscoveryReward|RewardItem|ItemType|NPC|LevelCapReward|CraftedItem|TieredRewardSet|Rank\d+Reward)$')
BASE='hunter/game system data/'
SCHEMA=BASE+'fruit/item/items.fruit'


def ref(text):
    m=REF.search(text)
    return m[2].upper() if m else ''


def title(text):
    return text.partition(' ')[2].strip().strip('"')


def val(text):
    m=REF.search(text)
    return m[1].strip('"') if m else title(text)


def proof(path,n,t):
    return [path,n,t]


def direct_fields(text):
    return [(n,t) for n,t,p in ac.blocks(text) if len(p)==1]


def defaults(path,text):
    candidates=[proof(path,n,t) for n,t,p in ac.blocks(text) if len(p)==1 and
                re.match(r'^class Item(?:\s*<|$)',p[0][1]) and re.fullmatch(r'ItemQuality myQuality \w+',t)]
    if len(candidates)!=1 or text.splitlines().count('class PrototypeLayout : Item')!=1:return
    if any('myQuality ' in t and p and p[0][1]=='class PrototypeLayout : Item' for n,t,p in ac.blocks(text)):return
    return candidates[0]


def quality_chart(path,text):
    """Only prove a quality gate for a single explicit weight-100 entry."""
    rows=list(ac.blocks(text))
    marks=[(n,t,p) for n,t,p in rows if t.startswith('myQuality ')]
    chances=[(n,t,p) for n,t,p in rows if t.startswith('myDropChance ')]
    if len(marks)!=1 or len(chances)!=1 or marks[0][2]!=chances[0][2]:return
    if not marks[0][2] or not marks[0][2][-1][1].startswith('LootQualityChartElement '):return
    if not re.fullmatch(r'myDropChance 100(?:\.0+)?',chances[0][1]):return
    return dict(quality=val(marks[0][1]),proof=[proof(path,n,t) for n,t,p in rows
                        if t.startswith(('myQuality ','myDropChance ','myMinLevel '))])


def parse_costs(path,text):
    """Preserve level brackets and coefficients. Do not silently add independent formulas."""
    tags={};quality={};formulas=defaultdict(list);money={};out=defaultdict(list)
    for n,t,p in ac.blocks(text):
        if not p:continue
        if t.startswith('myTag ') and p[-1][1].startswith('CraftingCurrencyDefinition '):tags[p]=(n,val(t))
        if t.startswith('myQuality ') and p[-1][1].startswith('CraftingCurrencyQuality '):quality[p]=(n,val(t))
        if t.startswith('myCurrencyDefinition '):money[p]=(n,val(t))
        if p[-1][1].startswith('BracketedCraftingValueFormula ') and t.split()[0] in ('myA','myB','myC','myMinItemLevel'):
            formulas[p].append((n,t))
    for parents,fields in formulas.items():
        key=next((parents[:i] for i in range(len(parents),0,-1) if parents[:i] in tags),None)
        tier=next((parents[:i] for i in range(len(parents),0,-1) if parents[:i] in quality),None)
        cur=next((parents[:i] for i in range(len(parents),0,-1) if parents[:i] in money),None)
        if not (key and tier and cur):continue
        params={t.split()[0]:val(t) for _,t in fields}
        if 'myC' not in params:continue
        fixed=all(re.fullmatch(r'-?0(?:\.0+)?',params.get(f,'0')) for f in ('myA','myB'))
        tag=tags[key][1]
        out[tag,quality[tier][1]].append(dict(tag=tag,currency=money[cur][1],bracket=params.get('myMinItemLevel',title(parents[-1][1])),
            amount=params['myC'].removesuffix('.0') if fixed else 'Level formula',path=path,fields=fields,
            lines=[tags[key][0],quality[tier][0],money[cur][0]]))
    return out


def materials(path,text):
    tags={};quality={};items=defaultdict(list);out=defaultdict(list)
    for n,t,p in ac.blocks(text):
        if not p:continue
        if p[-1][1].startswith('CraftingItemRequirementDefinition ') and t.startswith('myTag '):tags[p]=(n,val(t))
        if p[-1][1].startswith('CraftingItemRequirementQuality ') and t.startswith('myQuality '):quality[p]=(n,val(t))
        key=next((p[:i+1] for i,v in enumerate(p) if v[1].startswith('CraftingItemRequirement ')),None)
        if key and (t.startswith(('myItemTag ','myRequiredQuality ')) or
                    p[-1][1] in ('myAmount','myMinRequiredPower') and t.startswith(('myA ','myB ','myC '))):
            items[key].append((n,p[-1][1]+' / '+t if t.startswith(('myA ','myB ','myC ')) else t))
    for parents,fields in items.items():
        tag=next((tags[parents[:i]] for i in range(len(parents)) if parents[:i] in tags),None)
        tier=next((quality[parents[:i]] for i in range(len(parents)) if parents[:i] in quality),None)
        if tag and tier:
            out[tag[1],tier[1]].append(dict(name=title(parents[-1][1]),tag=tag[1],path=path,fields=fields))
    return out


def prototype(path,text):
    facts=[];sources=defaultdict(list);tags=defaultdict(list)
    rows=list(ac.blocks(text))
    for n,t,p in rows:
        if len(p)==1 and t.startswith(('myChangeLayoutCost ','myCurrency ')):facts.append(proof(path,n,t))
        if p and p[-1][1] in ('myLevelCosts','myRerollCosts') and t.startswith('int '):facts.append(proof(path,n,p[-1][1]+' / '+t))
        if len(p)>1 and p[-2][1].startswith('SourceInfo ') and p[-1][1]=='myItemTags' and t.startswith('ItemTag '):
            tags[p[:-1]].append((n,t.split()[-1]))
    for n,t,p in rows:
        if t.startswith('mySourceText '):
            desc=reward_intel.text(t)
            if desc:
                for line,tag in tags[p]:sources[tag].append([path,line,n,desc])
    return facts,sources


def source_type(o):
    if o['typ'] in ('BundleItem','EncryptedCacheItem') and ('cache' in o['path'].lower() or o['category']=='Cache'):return 'Cache'
    if '/projects/' in o['path'] or '/project_' in o['path']:return 'Project'
    if o['path'].endswith('_seasonlevel.mtieredrewardset'):return 'Season'
    return o['category']


def examine(text,path=''):
    """Separate group chance from item weight and split AND clauses by brace identity."""
    slots={};groups={};imports=[];lists={};conditions={}
    for n,t,p in ac.blocks(text):
        if not p and t.startswith('include '):imports.append(ac.reference(path,t))
        if not p and t.startswith('LootConditions '):
            conditions[n]=dict(line=n,name=title(t),fields=[])
        if p and p[0][0] in conditions and ' ' in t:conditions[p[0][0]]['fields'].append([n,t])
        if not p and t.startswith('LootItemList '):lists[n]=title(t)
        if t.startswith('LootGroup '):
            decl=re.split(r'\s+:\s+',t,maxsplit=1)
            groups[n]=dict(line=n,name=title(decl[0]),parent=decl[1].strip('"') if len(decl)>1 else '',
                          fields=[],chance='',chart='',use='',slots=[])
            continue
        if not p:continue
        group=next((groups[i] for i,s in reversed(p) if i in groups),None)
        if t.startswith('LootItem '):
            name=title(t)
            slots[n]=dict(name=name,line=n,group=group['line'] if group else 0,
                     shared=lists.get(p[0][0],''),fallback=any(s=='myBackupItemList' for i,s in p),
                     fields=[],inc={},exc={},weight='',chart='',table='')
            if group:group['slots'].append(n)
            continue
        slot=next((slots[i] for i,s in reversed(p) if i in slots),None)
        owner=slot or group
        if not owner:continue
        key=t.split()[0]
        if key=='ItemTag' and slot:
            branch=next(((i,s) for i,s in reversed(p) if s in ('myIncludeTags','myIncludeLootTags','myExcludeTags','myExcludeLootTags')),None)
            if branch:
                target=slot['exc' if 'Exclude' in branch[1] else 'inc']
                both=next((i for i,s in reversed(p) if s.startswith('LootTagsAND ')),None)
                target.setdefault(both or n,[]).append(t.split()[-1])
        if slot and p[-1][1].startswith('LootConditionIsInDarkZone ') and t=='myIsNegated TRUE':
            slot['outsideDZ']=True
        if p[-1][0]==owner['line']:
            if key=='myDropChancePercentage' and not slot:group['chance']=val(t)
            if key=='myDropWeight' and slot:slot['weight']=val(t)
            if key=='myQualityChart':owner['chart']=ref(t) or 'unresolved'
            if key=='myTable' and slot:slot['table']=ref(t)
            if key=='myLootItemList' and not slot and ' = ' in t:group['use']=val(t)
        if ' ' in t and not key.startswith('include'):
            owner['fields'].append([n,t])
    for slot in slots.values():
        for key in ('inc','exc'):
            slot[key]=[list(tags) for tags in dict.fromkeys(tuple(sorted(set(g))) for g in slot[key].values())]
    return dict(groups=list(groups.values()),slots=list(slots.values()),imports=imports,lists=list(lists.values()),conditions=list(conditions.values()))


def matching(rule,tag_index):
    """Return possible candidates and vetoes. A match does not establish a final roll."""
    def selected(clauses):
        result=set()
        for terms in clauses:
            if not terms:continue
            groups=[tag_index.get(tag,set()) for tag in terms]
            result.update(set.intersection(*groups))
        return result
    include=selected(rule['inc'])
    exclude=selected(rule['exc'])
    return sorted(include-exclude),sorted(include&exclude)


def indexed(raw,side,path):
    records=raw.execute(f'select path,doc from {side} where path in (?,?) and doc is not null',(path,'raw_files/'+path)).fetchall()
    if len(records)==1:return records[0][0],lookup.direct(raw,records[0][1]) or ''
    return path,''


def graph(db,raw,side,stop,progress):
    engine.check(stop)
    idx='ab'.index(side)
    nodes={};tables={};by_uid=defaultdict(list);by_path=defaultdict(list)
    tags=defaultdict(set);charts={};edges=[];issues=Counter();tracks=[]
    default=defaults(*indexed(raw,side,SCHEMA))
    crafting=indexed(raw,side,BASE+'juice/crafting/crafting_definitions.juice')
    costs=parse_costs(*crafting)
    required=materials(*crafting)
    proto,hints=prototype(*indexed(raw,side,BASE+'juice/crafting/prototypegear_definitions.juice'))
    blueprints.ensure(db)
    members=blueprints.memberships(db)
    blue={r[0]:json.loads(r[1]).get(side,{}) for r in db.execute('select k,payload from blueprint_info')}
    def node(k,o,cat):
        n=nodes[k]=dict(name=o['name'],cat=cat,path=o['path'],uid=o['uid'],typ=o['typ'],internal=o['internal'],fields=[],tags={})
        if o['uid'] and not o.get('duplicate'):by_uid[o['uid']].append(k)
        by_path[ac.canonical(o['path'])].append(k)
        return n
    query="""select o.k,o.payload from objects o where o.category in ("""+','.join('?'*len(CATS))+""")
        or o.k in (select k from locations where side=? and (path like '%/projects/%.juice'
            or path like '%/loot/loottables/%.juice' or path like '%_seasonlevel.mtieredrewardset'))"""
    for i,(k,data) in enumerate(db.execute(query,(*CATS,idx))):
        engine.check(stop)
        if i%1500==0:progress(f'{side.upper()} · {i:,} definitions')
        o=json.loads(data)[side]
        if not o:continue
        cat=source_type(o)
        text=lookup.direct(raw,o['doc']) or ''
        if cat=='LootQualityChart':
            if o['uid'] and not o.get('duplicate') and (chart:=quality_chart(o['path'],text)):charts[o['uid']]=chart
            continue
        if cat=='Project':
            # One project file can contain hundreds of independently named roots.
            projects={}
            for num,t,p in ac.blocks(text):
                if not p or not p[0][1].startswith('Project '):continue
                pr=projects.setdefault(p[0],{})
                if len(p)==1 and t.startswith('myName '):pr['name']=reward_intel.text(t)
                if t.startswith('myCompletionReward '):pr.setdefault('links',[]).append((num,ref(t)))
            for (num,header),pr in projects.items():
                if not pr.get('links'):continue
                uid=re.search(r'<\s*uid=([\da-fA-F]{32})\s*>',header)
                token=uid[1].upper() if uid else str(num)
                pk='project:'+o['path']+'#'+token
                internal=title(header.split(' <')[0])
                nodes[pk]=dict(name=pr.get('name') or internal,cat='Project',path=o['path'],uid=uid[1] if uid else '',
                              typ='Project',internal=internal,fields=[[num,header]],tags={})
                for ln,dest in pr['links']:edges.append((pk,ln,'Project reward',dest,''))
            continue
        if cat=='Season':
            tracks.extend([(k,p,entry) for p,entry in ac.tiers(o['path'],text)])
        if o['category']=='Loot table' or '/loot/loottables/' in o['path'] and o['path'].endswith('.juice'):
            cat='Loot table' if o['category']=='Loot table' else 'Shared rules'
            tables[k]=examine(text,o['path'])
        n=node(k,o,cat)
        if cat=='Season':
            n['name']=PurePosixPath(o['path']).stem.replace('tieredrewardset_','').split('_seasonlevel')[0].upper()+' · Season rewards'
        if cat in ITEMS:
            sets=list(members.get((idx,o['uid']),{}).values())
            if len(sets)==1 and sets[0]['k'].startswith('u:') and k.startswith('u:'):
                n['member']=sets[0]
                n['caption']=blueprints.caption({'set':sets[0]})
            for num,t,p in ac.blocks(text):
                f=t.split()[0]
                if len(p)==2 and p[-1][1]=='myTags' and f=='ItemTag':
                    tag=t.split()[-1];n['tags'][tag]=num;tags[tag].add(k)
                if len(p)==1 and f in ('myMinExpertise','myLayoutType','myLayoutSubType','myQuality','myValidDropLevelMin',
                    'myBlueprintCategory','myBlueprintSubCategory','myCraftedItemQualityOverride','myPrescriptedLevel',
                    'myReplaceTalent','myNumberOfGuaranteedItems','myMaxNumberOfLootItems','myIsUnlockedByDefault'):
                    n['fields'].append([num,t])
                if cat=='Schematic' and f in ('myAttributeUID','myValue','myValuePvP','myPercentage','myPercentagePvP'):
                    n['fields'].append([num,t])
            q=[val(t) for num,t in n['fields'] if t.startswith('myQuality ')]
            n['quality']=q[0] if len(q)==1 else ''
            if cat=='Schematic':
                n['hints']=[[tag,*h] for tag in n['tags'] for h in hints.get(tag,[])]
                if not q and default and o['roots']==1 and re.search(r'^PrototypeLayout [^\r\n]+>[ \t\r]*$',text,re.M):
                    n['quality']=default[2].split()[-1];n['default']=default
            if cat=='Blueprint':
                info=blue.get(k,{})
                n['name']=blueprints.title(o,info)
                n['info']=info
                n['caption']=blueprints.caption(info)
                quality=next((val(t) for num,t in n['fields'] if t.startswith('myCraftedItemQualityOverride ')),n['quality'])
                n['costs']=[v for tag in n['tags'] for v in costs.get((tag,quality),[])]
                n['required']=[v for tag in n['tags'] for v in required.get((tag,quality),[])]
        if cat=='Reward':
            levels=defaultdict(list)
            references={}
            for num,t,p in ac.blocks(text):
                if t.startswith('myMinLevel '):levels[p].append((num,val(t)))
                if t.startswith(('myItemTypeFile ','myRewardFile ','myLootTable ')):references[num]=p
                if t.startswith(('myCurrencyName ','myMinLevel ','myMaxLevel ','myConstant3 ','myRewardOnce ','myAmount ','myCurrency ','myWeight ','myMinAmount ','myMaxAmount ')):
                    n['fields'].append([num,t])
                if t.startswith(('myItemTypeFile ','myRewardFile ')):
                    edges.append((k,num,t.split()[0],ac.reference(o['path'],t),''))
            # A sibling reward in the same file may have a different minimum.
            if levels:
                n['minimums']={ln:levels[p][0] for ln,p in references.items() if len(levels[p])==1}
        if cat in ('Mission','Bounty','NPC','Vendor','Project','MissionPrimeTargetClimaxData'):
            for num,t in direct_fields(text):
                if t.startswith(('myDifficulty ','myRequiredFaction ','myNamedZone ','myMinLevel ','myIsInvaded ')):
                    n['fields'].append([num,t])
    progress(side.upper()+' · Shared lists and source links')
    for path,doc in raw.execute(f"""select path,doc from {side} where (path glob 'hunter/game system data/rejuice/*.rejuice'
                       or path glob 'raw_files/hunter/game system data/rejuice/*.rejuice') and doc is not null"""):
        engine.check(stop)
        text=lookup.direct(raw,doc) or ''
        if not re.search('^LootItemList ',text,re.M):continue
        k='list:'+ac.canonical(path)
        node(k,dict(name=PurePosixPath(path).stem,internal=PurePosixPath(path).stem,path=path,uid='',typ='LootItemList'),'Shared list')
        tables[k]=examine(text,path)
    def unique(mapping,x):
        return mapping[x][0] if len(mapping.get(x,[]))==1 else None
    for source,kind,target,line in db.execute("""select source,kind,target,line from edges where side=? and kind!='include'
                    and (kind like '%LootTable' or kind like '%Reward' or kind in ('myTable','myItemType','myNPC','myCraftedItem','myRewardItem','myTieredRewardSet'))""",(idx,)):
        if not EDGE.match(kind):continue
        k=unique(by_path,ac.canonical(source))
        if not k:continue
        dst=unique(by_uid,target)
        if dst and dst!=k:edges.append((k,line,kind,dst,''))
        elif kind not in ('myNormalReward','myNPC','myTieredRewardSet'):issues['Unresolved references']+=1
    for k,path,entry in tracks:
        target=unique(by_path,path)
        if target:
            edges.append((k,entry['evidence'][0]['line'],'Season reward',target,entry['title']))
            nodes[target].setdefault('tracks',[]).append(entry)
    links=[]
    for src,line,kind,target,desc in edges:
        if kind in ('myItemTypeFile','myRewardFile'):target=unique(by_path,target)
        if kind=='Project reward':target=unique(by_uid,target)
        if target and target in nodes:links.append([src,line,kind,target,desc])
        else:issues['Unresolved reward targets']+=1
    progress(side.upper()+' · Matching loot selectors')
    audits={}
    for k,table in tables.items():
        engine.check(stop)
        imports=[unique(by_path,p) for p in table.pop('imports')]
        scope=[k]+[q for q in imports if q in tables]
        indexed_groups={g['line']:g for g in table['groups']}
        for g in table['groups']:
            cond=next((t.partition(' = ')[2].strip('"') for _,t in g['fields'] if t.startswith('myConditions = ')),None)
            if cond:
                matches=[(q,c['line']) for q in scope for c in tables[q]['conditions'] if c['name']==cond]
                if len(matches)==1:g['conditions']=matches[0]
            if g['parent']:
                choices=[(q,p) for q in scope for p in tables[q]['groups'] if p['name']==g['parent']]
                if len(choices)==1:
                    q,parent=choices[0]
                    g['inherit']=[q,parent['line']]
                    if not g['chance']:g['inheritedChance']=parent['chance']
                    if not g['chart']:g['inheritedChart']=parent['chart']
                    if not g['use'] and not g['slots']:g['use']=parent['use']
                else:issues['Unresolved group parents']+=1
            if g['use']:
                owners=[q for q in scope for name in tables[q]['lists'] if name==g['use']]
                if len(owners)==1:
                    g['listKey']=owners[0]
                    if owners[0]!=k:links.append([k,g['line'],'Shared list',owners[0],g['use']])
                else:issues['Unresolved shared lists']+=1
        for slot in table['slots']:
            slot['items'],slot['blocked']=matching(slot,tags)
            slot['items']=[a for a in slot['items'] if a!=k]
            if slot['table']:slot['target']=unique(by_uid,slot['table'])
            if not slot['inc'] or slot['fallback']:continue
            g=indexed_groups.get(slot['group'])
            if not g or not any(tag.startswith('Schematic_Source_') for clause in slot['inc'] for tag in clause):continue
            if not re.search('sealed_cache_prototype_schematics_',nodes[k]['path'],re.I):continue
            uid=g['chart'] or g.get('inheritedChart','')
            chart=charts.get(uid) if not slot['chart'] or slot['chart']==uid else None
            audit=audits.setdefault(k,dict(passKeys=[],blocked=[],unknown=[],fallback=[],chart=chart,groups=[]))
            audit['groups'].append(g['line'])
            for item in slot['items']+slot['blocked']:
                it=nodes[item]
                if it['cat']!='Schematic':continue
                if item in slot['blocked']:state='blocked'
                elif not chart or not it.get('quality'):state='unknown'
                else:state='passKeys' if it['quality']==chart['quality'] else 'blocked'
                if item not in audit[state]:audit[state].append(item)
        if k in audits:
            audits[k]['fallback']=[s['line'] for s in table['slots'] if s['fallback'] and s['group'] in audits[k]['groups']
                                    and ['Prototype_Core_Resource'] in s['inc']]
    return dict(nodes=nodes,links=links,tables=tables,audits=audits,prototype=proto,issues=issues)


def packet(db,raw,stop,progress=lambda text:None):
    meta=insights.metadata(raw)
    result=dict(labels=meta['labels'],run=meta['id'],version='0.9.3')
    for s in 'ab':
        result[s]=graph(db,raw,s,stop,progress)
    return result


def write(folder,db,raw,stop,selected='',progress=lambda text:None):
    path=Path(folder)/FILE
    data=packet(db,raw,stop,progress)
    engine.check(stop)
    data['selected']=selected
    progress('Preparing offline loot explorer')
    encoded=base64.b64encode(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=3,mtime=0)).decode()
    template=Path(__file__).with_name('loot.html').read_text('utf-8-sig')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        draft=Path(temp)/FILE
        draft.write_text(report_html(template).replace('__LOOT__',encoded),'utf8')
        engine.check(stop)
        draft.replace(path)
    return path
