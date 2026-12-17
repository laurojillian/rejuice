"""Trace acquisition of the exact recipe separately from the crafted item."""
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3

from lookup import direct

ATLAS='https://prototrack.gg/blueprints.php'
# The Atlas documents an in-game confirmation on Nov 27, 2026. A season tag
# alone does not establish a Journey reward. Require the exact recipe and set.
FIELD_GENERAL='B00501356AE853DB00038664B0D01099'
JOURNEY={
    'B00501356AFA7D84000386ABA4A4305A','B00501356AFA7D91000386B0525DF2BF',
    'B00501356AFA7D76000386A6BCED935A','B00501356AFA7D1F000386979E2D7297',
    'B00501356AFA7D5B0003869C8975C086','B00501356AFA7D69000386A1AA0A66CC',
}
CACHE='FB6E28D2643FDC6B00072029B465BA9F'
TAG='Descent_Blueprint_Cache'
UID=r'[0-9A-Fa-f]{32}'
SEASON=re.compile(r'tieredrewardset_y(\d+)_?s(\d+)_seasonlevel\.mtieredrewardset$')
TRACKS={'myNormalTierRewards':'Standard','myVIPTierRewards':'Premium'}


def canonical(path):
    return path.lower().replace('\\','/').removeprefix('raw_files/')


def reference(path,field):
    value=field.split(maxsplit=1)[1].strip('"').lower().replace('\\','/')
    if value.startswith('./'):value=str(PurePosixPath(path).parent/value[2:])
    return canonical(value)


def blocks(text):
    """Yield Hunter lines with their actual brace ancestry and original line numbers."""
    stack=[]
    last=None
    for n,line in enumerate(text.splitlines(),1):
        s=line.strip()
        if not s:continue
        if s=='{':
            if not last:return
            stack.append(last)
        elif s=='}':
            if not stack:return
            stack.pop()
        else:
            last=(n,s)
            yield n,s,tuple(stack)


def evidence(path,line,field):
    return dict(path=path,line=line,field=field)


def tiers(path,text):
    """Join reward entries to their declarations by UID within a single track file."""
    season=SEASON.fullmatch(PurePosixPath(path).name)
    if not season:return
    code='Y'+season[1]+'S'+season[2]
    definitions=defaultdict(list)
    entries=defaultdict(dict)
    for n,s,parents in blocks(text):
        if not parents:continue
        if len(parents)==1 and s.startswith('myReward '):
            m=re.match(r'TieredReward .+?<\s*uid=('+UID+r')\s*>',parents[0][1])
            if m:definitions[m[1].upper()].append((reference(path,s),evidence(path,n,s)))
        if len(parents)!=3 or not parents[0][1].startswith('TieredRewardSet '):continue
        if parents[1][1] not in TRACKS or not parents[2][1].startswith('TieredRewardEntry '):continue
        e=entries[parents]
        if s.startswith('myScore ') and s.split()[-1].isdigit():
            e.setdefault('level',[]).append((int(s.split()[-1]),evidence(path,n,s)))
        if s.startswith('myNormalReward '):
            match=re.search(r'=\s*.+\s+('+UID+r')$',s)
            if match:e.setdefault('ref',[]).append((match[1].upper(),evidence(path,n,s)))
    for parents,e in entries.items():
        if len(e.get('level',[]))!=1 or len(e.get('ref',[]))!=1:continue
        uid,ref=e['ref'][0]
        if len(definitions[uid])!=1:continue
        reward,decl=definitions[uid][0]
        level,score=e['level'][0]
        track=TRACKS[parents[1][1]]
        prestige=' · Prestige Bronze' if 'prestige bronze' in parents[2][1].lower() else ''
        title=f'{code} · {track} track · Level {level}'+prestige
        yield reward,dict(kind='track',title=title,season=code,track=track,level=level,
                          basis='Export · Season reward',note='The reward lists this blueprint directly.',
                          evidence=[score,ref,decl])


def grants(path,text):
    for n,s,parents in blocks(text):
        if not s.startswith('myItemTypeFile ') or len(parents)!=3:continue
        if (parents[0][1].startswith('RewardGroup ') and parents[1][1]=='myRewards'
                and parents[2][1].startswith('RewardItem ')):
            yield reference(path,s),evidence(path,n,s)


def item_tag(text,tag):
    for n,s,parents in blocks(text):
        if len(parents)==2 and parents[-1][1]=='myTags' and s.startswith('ItemTag ') and s.split()[-1]==tag:
            return n,s
    return None


def selector(path,text):
    hits=[]
    for n,s,parents in blocks(text):
        if not any(t.startswith('LootGroup ') and t.split(maxsplit=1)[1].strip('"')=='Blueprints' for _,t in parents):continue
        if s.startswith(('myExclude','LootCondition','LootTagsAND ')):return None
        if s.startswith('ItemTag '):
            if parents[-1][1]!='myIncludeLootTags' or s.split()[-1]!=TAG:return None
            hits.append(evidence(path,n,s))
    return hits[0] if len(hits)==1 else None


def cache_route(db,raw,side):
    def unique(uid):
        rows=db.execute('select o.payload from locations l join objects o using(k) where l.side=? and l.uid=? limit 2',
                        (side,uid)).fetchall()
        if len(rows)==1:return json.loads(rows[0][0])['ab'[side]]
    cache=unique(CACHE)
    if not cache:return
    links=db.execute("select target,line from edges where side=? and source=? and kind='myLootTable'",
                     (side,cache['path'])).fetchall()
    if len(links)!=1:return
    uid,line=links[0]
    table=unique(uid)
    if not table or table['category']!='Loot table':return
    tag=selector(table['path'],direct(raw,table['doc']))
    if tag:return [evidence(cache['path'],line,'myLootTable → '+table['internal']),tag]


def read_routes(db,raw,side,tracks,recipes):
    letter='ab'[side]
    routes=defaultdict(list)
    by_path=defaultdict(list)
    for obj in recipes:by_path[canonical(obj['path'])].append(obj)
    reward_paths=defaultdict(list)
    for obj in tracks:
        for path,entry in tiers(obj['path'],direct(raw,obj['doc'])):
            reward_paths[path].append(entry)
    for path,entries in reward_paths.items():
        if not path.endswith('.mreward'):continue
        rows=raw.execute(f'select path,doc from {letter} where path in (?,?)',(path,'raw_files/'+path)).fetchall()
        if len(rows)!=1 or not rows[0][1]:continue
        actual,doc=rows[0]
        for dest,proof in grants(actual,direct(raw,doc)):
            hits=by_path.get(dest,[])
            if len(hits)!=1:continue
            for entry in entries:
                routes[hits[0]['path']].append(dict(entry,evidence=entry['evidence']+[proof]))
    cache=cache_route(db,raw,side)
    for obj in recipes:
        path=obj['path']
        if not obj['doc'] or len(by_path[canonical(path)])!=1:continue
        if not cache and obj['uid'] not in JOURNEY:continue
        text=direct(raw,obj['doc'])
        if cache and (tag:=item_tag(text,TAG)):
            routes[path].append(dict(kind='pool',title='Descent · Reconstructed Cache',basis='Export · Cache pool',
                note='Eligible for the blueprint pool. A specific blueprint is not guaranteed.',
                evidence=cache+[evidence(path,*tag)]))
        if obj['uid'] in JOURNEY and not obj.get('duplicate') and (tag:=item_tag(text,'Y8S4_Blueprint')):
            routes[path].append(dict(kind='journey',title='Y8S4 · Spearfall Season Journey',
                basis='In-game confirmation · ProtoTrack Blueprint Atlas',url=ATLAS,confirmed='2026-11-27',
                note='The export identifies the season only. The exact Journey objective is unknown.',
                evidence=[evidence(path,*tag)]))
    return routes


def index(db):
    """Build read-only routes once per analysis connection, without rebuilding an index."""
    filename=db.execute('pragma database_list').fetchone()[2]
    if not filename:return {}
    path=Path(filename).with_name('Index.sqlite3')
    if not path.is_file():return {}
    records=[json.loads(r[0]) for r in db.execute(
        "select payload from objects where category in ('Blueprint','TieredReward','TieredRewardSet')")]
    result={}
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as raw:
        run=json.loads(db.execute('select summary from about').fetchone()[0])['run']
        if json.loads(raw.execute("select val from meta where key='info'").fetchone()[0])['id']!=run:return {}
        for i,s in enumerate('ab'):
            objects=[r[s] for r in records if r[s]]
            tracks=[o for o in objects if o['path'].endswith('_seasonlevel.mtieredrewardset')]
            recipes=[o for o in objects if o['category']=='Blueprint']
            if not recipes:continue
            for p,routes in read_routes(db,raw,i,tracks,recipes).items():
                result[i,p]=sorted(routes,key=lambda r:(r['kind']!='track',r.get('track')=='Premium',r['title']))
    return result


def verified(routes,info):
    return [r for r in routes if r['kind']!='journey' or info.get('set',{}).get('uid')==FIELD_GENERAL]


def short(routes):
    if not routes:return 'Unknown'
    primary=routes[0]
    if primary['kind']=='journey':return 'Y8S4\nSeason Journey'
    if primary['kind']=='pool':return 'Descent\nCache pool'
    extra='Premium track' if primary['track']=='Premium' else 'Standard track'
    if any(r['kind']=='pool' for r in routes):extra='Descent pool'
    elif any(r.get('track')=='Premium' for r in routes[1:]):extra='+ Premium'
    elif len(routes)>1:extra='+ More'
    return primary['season']+' · Lv. '+str(primary['level'])+'\n'+extra
