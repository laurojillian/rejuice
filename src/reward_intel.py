"""Read effective NPC and bounty fields from the indexed export. No network lookups."""
from branding import report_html
from pathlib import Path
import json,re,tempfile
import engine,insights,lookup
from definitions import ROOT,UID

CATEGORIES=('NPC','Bounty')
LEVELS=('Normal','Hard','Challenging','Heroic')
SOURCE='https://www.ubisoft.com/en-gb/game/the-division/the-division-2/news-updates/3uzDeXIWYA8ppeSIcmr0md/tuy8s41-polar-light-event-central-park-updates-more'
DRIFA='rog_boss_alpha_y8s4_rogueagent'
UNLEASHED='rog_boss_bravo_y8s4_rogueagent'
WINTER=re.compile(r'bnt_h_y8_s4_boss_0([123])(?:_challenge|_hard|_heroic)?$')
NOTES={
 DRIFA:'Open world · Drífa’s mask and a Polar Key. A Weapon Damage Core Schematic can also drop for either a Brand Set or a Gear Set.',
 UNLEASHED:'Civic Center · Solo · Heroic. The announcement leaves the special reward unnamed. The Drífa Unleashed VFX Backpack Trophy belongs to the 10 million key community milestone.',
 '1':'Freeze Followers can drop Curious Spark. Each player rolls separately and higher world difficulty improves the chance. No exact live rate is published.',
 '2':'The investigation continues toward Jökull. The announcement does not assign individual Treasury Cache Keys to specific stages.',
 '3':'The chain ends at four Treasury Caches. Use keys earned from bounties. Featured Exotic rolls include Ravenous, Steel & Sons, Vindicator and Prima Donna. Unused keys expire after the event.',
 'Jökull':'Open world · Arm Patch and a Polar Key. A possible Armor Core Schematic comes in Brand Set and Gear Set versions. No matching new NPC definition by this name in this snapshot.'
}

def note(obj):
    name=obj['internal'].lower()
    m=WINTER.fullmatch(name)
    return NOTES.get(m[1] if m else name,'')

def matchline(rows,key):
    return next(((n,s) for n,s in rows if s.split(' ',1)[0]==key),(None,''))

def value(s):
    return s.split(' ',1)[-1].strip('" ')

def text(s):
    m=re.search(r'text\s*=\s*\\"(.*?)\\",\s*type',s)
    return re.sub('<[^>]+>','',m[1]).replace(r'\n',' ').strip() if m else ''

def groups(rows):
    """Keep weights, tags and conditions separate from the group's own chance."""
    result=[]
    depth=0
    active=None
    for n,s in rows:
        if s.startswith('LootGroup '):
            active=dict(name=value(s),line=n,fields=[],chance=None)
            result.append(active)
            level=depth
        if s=='{':depth+=1
        if s=='}':
            depth-=1
            if active and depth<=level:active=None
        if not active:continue
        if s.startswith('myDropChancePercentage ') and depth==level+1:
            active['chance']=value(s)
        if s.startswith(('myDropChancePercentage ','myDropWeight ','LootCondition','myGlobalDifficulty ',
                         'myIsNegated ','ItemTag ','myLootItemList =','myTable ','myMinItems ','myMaxItems ')):
            active['fields'].append([n,s])
    return result

def summarize(gs):
    out=[]
    for group in gs:
        name=re.sub(r'^Drop \d+ - ','',group['name'])
        tags=[s.split()[-1] for n,s in group['fields'] if s.startswith('ItemTag ')]
        if 'Optimization_Material_Gear' in tags and 'Optimization_Material_Weapon' in tags:
            name='Optimization materials (gear / weapon)'
        elif tags and (name.startswith('New LootGroup') or any('Y8S3' in t for t in tags)):
            name=' / '.join(tags)
        if group['chance'] is not None:name+=' ('+group['chance'].removesuffix('.0')+'% group chance)'
        if name not in out:out.append(name)
    return ' · '.join(out[:9])+(' · …' if len(out)>9 else '')

class Reader:
    def __init__(self,db,raw,side='b'):
        self.db=db
        self.raw=raw
        self.side=side
        self.index='ab'.index(side)
        self.docs={}

    def lines(self,o):
        if not o or not o.get('doc'):return []
        if o['doc'] not in self.docs:
            self.docs[o['doc']]=[(n,s.strip()) for n,s in enumerate(lookup.direct(self.raw,o['doc']).splitlines(),1) if s.strip()]
        return self.docs[o['doc']]

    def by_ref(self,s):
        u=re.search(r'=\s*.+\s+('+UID+r')$',s)
        if u:
            keys=self.db.execute('select k from locations where uid=? and side=? limit 2',(u[1].upper(),self.index)).fetchall()
        else:
            m=re.search(r'"([^"]+\.\w+)"$',s)
            if not m:return None
            p=m[1].lower().replace('\\','/')
            keys=self.db.execute('select k from locations where side=? and path in (?,?) limit 2',(self.index,p,'raw_files/'+p)).fetchall()
        if len(keys)==1:return insights.item(self.db,keys[0][0])[self.side]

    def hierarchy(self,obj):
        seen=set()
        while obj and obj['path'] not in seen and len(seen)<10:
            seen.add(obj['path'])
            yield obj
            rows=self.lines(obj)
            root=next((s for n,s in rows if ROOT.match(s)), '')
            if '>' not in root or not root.split('>',1)[1].strip().startswith(':'):break
            parent=root.split('>',1)[1].strip()[1:].strip(' "').lower()
            paths={s for n,s in rows if s.startswith('include ') and Path(value(s)).stem.lower()==parent
                   and Path(value(s)).suffix==Path(obj['path']).suffix}
            obj=self.by_ref(paths.pop()) if len(paths)==1 else None
            if obj and obj['internal'].lower()!=parent:break

    def rawfile(self,p):
        hits=self.raw.execute(f'select doc from {self.side} where path in (?,?) and doc is not null',(p,'raw_files/'+p)).fetchall()
        return dict(path=p,doc=hits[0][0]) if len(hits)==1 else None

    def read(self,obj):
        chain=list(self.hierarchy(obj))
        out=dict(name=obj['name'],category=obj['category'],side=self.side,path=obj['path'],uid=obj['uid'],
                 internal=obj['internal'],difficulty='',summary=[],tables=[],sources=[],notice=[],announcement=note(obj))
        def add(k,v):
            if v:out['summary'].append([k,v])
        def record(o,n,s):
            if n:
                e=dict(path=o['path'],line=n,field=s)
                if e not in out['sources']:out['sources'].append(e)
            return s
        def field(key):
            for o in chain:
                n,s=matchline(self.lines(o),key)
                if s:return record(o,n,s)
            return ''
        def loot(key,label):
            ref=field(key)
            if not ref:return
            table=self.by_ref(ref)
            if not table:
                out['notice'].append(label+' reference unresolved.')
                return
            gs=groups(self.lines(table))
            out['tables'].append(dict(label=label,path=table['path'],name=table['internal'],groups=gs))
            add(label,summarize(gs) if len(gs)<=12 and gs else table['internal']+f' · {len(gs)} explicit groups')
            if any('y8s3' in s.lower() for g in gs for _,s in g['fields']):
                out['notice'].append('Older Y8S3 tags remain in the table. These values do not establish active Polar Light drops.')
        if obj['category']=='NPC':
            loot('myLootTable','NPC loot')
            add('Inspect text',text(field('myGameplayInfo')))
            if obj['internal'].lower()==UNLEASHED:
                ui=self.rawfile('hunter/ui/graphs/sesonalevent_wintereventdetails.muigraph.decompiled')
                for n,s in self.lines(ui):
                    if s.startswith('text = ') and 'Drífa' in s and 'Heroic' in s:
                        add('Exported challenge hint',record(ui,n,s).split('"',1)[1].rsplit('"',1)[0])
                        if 'Financial District' in s:out['notice'].append('Location conflict. Ubisoft names Civic Center in the December 16 notes.')
            return out
        winter=WINTER.fullmatch(obj['internal'].lower())
        if winter and winter[1]=='1':
            graph=self.rawfile('hunter/skillscript/skillscript_winter_event_2026_player.mskillscriptgraph.decompiled')
            for n,s in self.lines(graph):
                m=re.fullmatch(r'#&('+UID+r'),?',s)
                if not m:continue
                table=self.by_ref('= graph '+m[1])
                if not table or table['internal'].lower()!='ltdrp_npc_y8s4_winterevent_bounty_drops':continue
                record(graph,n,s)
                gs=groups(self.lines(table))
                out['tables'].append(dict(label='Event lead',path=table['path'],name=table['internal'],groups=gs))
                add('Event lead',summarize(gs))
                out['notice'].append('The event script references these groups. Their chances are per table roll, not per kill.')
                break
        diff=field('myDifficulty')
        if not diff and not any(re.search(r'>\s*:',s) for n,s in self.lines(chain[-1]) if ROOT.match(s)):
            schema=self.rawfile('hunter/game system data/fruit/bounty/bounty.fruit')
            for n,s in self.lines(schema):
                if s.startswith('MissionDifficulty myDifficulty '):
                    diff='myDifficulty '+record(schema,n,s).split()[-1]
                    break
        out['difficulty']={'Challenge':'Challenging'}.get(value(diff),value(diff))
        zone=self.by_ref(field('myNamedZone'))
        if zone:add('District',zone['name'])
        for o in chain:
            if not matchline(self.lines(o),'myTargetBossInstances')[1]:continue
            targets=[]
            for n,s in self.lines(o):
                if s.startswith('myNPC '):
                    target=self.by_ref(record(o,n,s))
                    targets.append(target['name'] if target else 'Unresolved NPC')
            add('Target references',' + '.join(targets))
            break
        reward=self.by_ref(field('myReward'))
        if reward:
            for n,s in self.lines(reward):
                if not s.startswith(('RewardBounty ','RewardXP ')) or '=' not in s:continue
                linked=self.by_ref(record(reward,n,s))
                if not linked:continue
                detail=self.lines(linked)
                if s.startswith('RewardBounty '):
                    k,line=matchline(detail,'myBounty')
                    target=self.by_ref(record(linked,k,line))
                    k,line=matchline(detail,'myStartsAutomatically')
                    auto=record(linked,k,line).endswith(' TRUE')
                    if target:
                        out['nextPath']=target['path']
                        add('Completion',('Auto-starts ' if auto else 'Unlocks ')+target['name'])
                else:
                    modes=[record(linked,k,l).split()[-1] for k,l in detail if l.startswith('MissionDifficulty ')]
                    add('Completion','XP reference'+(' · mission filter '+', '.join(modes) if modes else '')+' · amount unresolved')
                    if modes and value(diff) not in modes:
                        out['notice'].append('The XP filter differs from this difficulty. Payout is unconfirmed.')
            if not any(k=='Completion' for k,v in out['summary']):add('Reward reference',reward['internal'])
        if field('myDenyRewardIfOwnerNotPresent').endswith(' TRUE'):add('Eligibility','Bounty owner must be present.')
        loot('myPrimaryBossLootTable','Primary boss')
        loot('mySecondaryBossesLootTable','Secondary table')
        add('Briefing',text(field('myDescription')))
        return out


def new_entries(db,raw,stop):
    reader=Reader(db,raw)
    records=[]
    for key, in db.execute("select k from objects where status='B only' and category in ('Bounty','NPC')"):
        engine.check(stop)
        records.append(reader.read(insights.item(db,key)['b']))
    def order(r):
        name=r['internal'].lower()
        rank={DRIFA:0,UNLEASHED:1}.get(name,2)
        return (rank,r['category']!='NPC',name.split('_boss_')[-1][:2] if WINTER.fullmatch(name) else r['name'],
                LEVELS.index(r['difficulty']) if r['difficulty'] in LEVELS else 9)
    return sorted(records,key=order)

def build(folder,db,raw,stop):
    records=new_entries(db,raw,stop)
    if not records:raise ValueError('No new NPC or bounty definitions.')
    winter=any(r['announcement'] for r in records)
    data=dict(labels=insights.metadata(raw)['labels'],records=records,source=SOURCE if winter else '',
              related=NOTES['Jökull'] if winter and not db.execute(
                  "select 1 from objects where category='NPC' and name like '%jöKull%' and status!='A only'").fetchone() else '')
    template=Path(__file__).with_name('reward_list.html').read_text('utf-8-sig')
    html=report_html(template).replace('__DATA__',json.dumps(data,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c'))
    path=Path(folder)/'Rewards.html'
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        file=Path(temp)/path.name
        file.write_text(html,'utf8')
        engine.check(stop)
        file.replace(path)
    return path
