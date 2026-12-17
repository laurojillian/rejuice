"""Player-facing interpretations of local snapshot evidence. No live drop estimates."""
import re
from collections import defaultdict
from pathlib import PurePosixPath
from acquisition import blocks,canonical,evidence,tiers,UID
from lookup import direct

ROOT='hunter/game system data/juice/'
LOOT=ROOT+'loot/loottables/'
REWARDS=ROOT+'rewards/'


def impact(text,basis='Configuration',sources=()):
    return dict(text=text,basis=basis,sources=list(sources))


def read(raw,side,path):
    assert side in ('a','b')
    rows=raw.execute(f'select path,doc from {side} where path in (?,?)',(path,'raw_files/'+path)).fetchall()
    if len(rows)!=1 or not rows[0][1]:return path,''
    return rows[0][0],direct(raw,rows[0][1]) or ''


def item_tags(text):
    return {s.split()[-1] for n,s,p in blocks(text)
            if len(p)==2 and p[-1][1]=='myTags' and s.startswith('ItemTag ')}


def target_rule(raw,side,brand):
    """Recognize only the standard non-DZ named branch and its exact AND pair."""
    path,text=read(raw,side,LOOT+'ltdrp_target_'+brand.lower()+'.mloottable')
    rows=list(blocks(text))
    roots=[p+((n,s),) for n,s,p in rows if s=='LootItem Named' and len(p)==1
           and p[0][1]=='LootItemList LootItemList_'+brand]
    if len(roots)!=1:return
    root=roots[0]
    zones=[]
    tags=defaultdict(list)
    for n,s,p in rows:
        if p[:2]!=root:continue
        if (len(p)==5 and p[2][1]=='myConditions' and p[3][1]=='myConditionList'
                and p[-1][1].startswith('LootConditionIsInDarkZone ') and s=='myIsNegated TRUE'):
            zones.append([evidence(path,*p[-1]),evidence(path,n,s)])
        if len(p)==4 and s.startswith('ItemTag ') and p[-1][1].startswith('LootTagsAND ') and p[-2][1]=='myIncludeLootTags':
            tags[p].append(evidence(path,n,s))
    if len(zones)!=1 or len(tags)!=1:return
    pair=next(iter(tags.values()))
    required={e['field'].split()[-1] for e in pair}
    if required!={'Named_Item','Named_'+brand}:return
    if not any(s.startswith('myLootItemList = LootItemList_'+brand+' ') for n,s,p in rows):return
    return required,[dict(e,side=side) for e in zones[0]+pair]


def season_filter(raw,tags,named):
    """Follow track -> reward -> loot table UID -> same AND block, in B only."""
    for code in sorted({s.split('_')[0] for s in tags if re.fullmatch(r'Y\d+S\d+_Named_\w+',s)}):
        track,body=read(raw,'b',REWARDS+'tieredrewardset_'+code.lower()+'_seasonlevel.mtieredrewardset')
        for path,entry in tiers(track,body):
            if not path.endswith('.mreward') or not path.startswith(REWARDS):continue
            reward,text=read(raw,'b',path)
            if 'myLootTable ' not in text:continue
            imports={canonical(s.split('"')[1]) for s in text.splitlines() if s.startswith('include "') and s.endswith('.mloottable"')}
            reward_lines=list(blocks(text))
            for n,s,p in reward_lines:
                if len(p)!=3 or p[1][1]!='myRewards' or not p[2][1].startswith('RewardLoot '):continue
                match=re.fullmatch(r'myLootTable .*?= (\w+) ('+UID+r')',s)
                if not match:continue
                table=LOOT+match[1].lower()+'.mloottable'
                if table not in imports:continue
                table,data=read(raw,'b',table)
                groups=defaultdict(list)
                for line,v,parents in blocks(data):
                    if len(parents)<3 or not v.startswith('ItemTag '):continue
                    if not parents[-1][1].startswith('LootTagsAND ') or parents[-2][1]!='myIncludeLootTags':continue
                    if not re.fullmatch(r'LootTable '+match[1]+r' < uid='+match[2]+r' >',parents[0][1],re.I):continue
                    groups[parents].append(evidence(table,line,v))
                for group in groups.values():
                    needed={e['field'].split()[-1] for e in group}
                    if named in needed and needed<=tags and any(t.startswith(code+'_Named_') for t in needed):
                        levels=[evidence(reward,num,v) for num,v,scope in reward_lines if scope==p and v.startswith('myMinLevel ')]
                        title=entry['title']
                        if len(levels)==1 and levels[0]['field'].split()[-1].isdigit():
                            title+=' · minimum player level '+levels[0]['field'].split()[-1]
                        return title,[dict(e,side='b') for e in entry['evidence']+[evidence(reward,n,s)]+levels+group]


def named_filter(raw,x,y,brand,brand_name):
    named='Named_'+brand
    before,after=item_tags(x),item_tags(y)
    if named in before or not {brand,named,'Named_Item'}<=after or not {brand,'Named_Item'}<=before:return
    a,b=target_rule(raw,'a',brand),target_rule(raw,'b',brand)
    if not a or not b or a[0]!=b[0]:return
    text=f'This item now matches the named-item filter for {brand_name} targeted loot outside the Dark Zone.'
    sources=a[1]+b[1]
    track=season_filter(raw,after,named)
    if track:
        text+=f' It also matches the season reward filter ({track[0]}).'
        sources+=track[1]
    text+=' The tag changes no stats. Drop odds remain unknown.'
    return impact(text,'Verified filter match',sources)


def structural(raw,record,x,y,changes,brand_name=None):
    if not changes:return impact('No reliable field comparison is available.','Unclear')
    obj=record['b']
    category=obj['category']
    first=changes[0]
    field=first['field']
    fields={v['field'] for v in changes}
    def value(c,side):return (c[side] or {}).get('value','')
    a,b=value(first,'a'),value(first,'b')
    for c in changes:
        if c['field']=='myIsDestroyableFlag' and value(c,'b')=='False':
            if c.get('default',{}).get('value')=='TRUE' or value(c,'a')=='True':
                return impact('You should no longer be able to destroy this schematic.' if category=='Schematic'
                              else 'You should no longer be able to destroy this item.','Expected behavior')
            return impact('Destruction is explicitly disabled in B. The previous behavior may have been inherited.')
        if c['field']!='ItemTag':continue
        old,new=value(c,'a'),value(c,'b')
        if brand_name and re.fullmatch(r'Brand_\w+',old) and new=='Named_'+old:
            result=named_filter(raw,x,y,old,brand_name)
            if result:return result
        if new=='Prototype_Core_Resource' and ' / myBackupItemList / ' in c['context'] and 'Drop Schematic' in c['context']:
            return impact('If the schematic roll needs a fallback, this cache can award a Prototype Core. It is not an extra guaranteed reward.')
        if new=='Prometheus_DropRestricted' and 'myExcludeLootTags' in c['context']:
            return impact('The affected reward slots exclude items marked with this restriction. Other loot sources can use different rules.')
        if new=='Prometheus_DropRestricted' and new in item_tags(y) and new not in item_tags(x):
            path,body=read(raw,'b',LOOT+'ltref_vendor_trader_conflict.mloottable')
            refs=[dict(evidence(path,n,s),side='b') for n,s,p in blocks(body)
                  if p and p[-1][1]=='myExcludeLootTags' and s.startswith('ItemTag ') and s.endswith(' '+new)]
            if refs:
                return impact('Some Conflict vendor slots exclude items with this tag. The tag alone cannot tell us whether this item was previously offered or whether other drops changed.','Exclusion filter',refs[:1])
    groups=[value(c,'b') for c in changes if c['field']=='LootGroup' and c['op']=='Added']
    if any('Heroic White Tusk' in v for v in groups) and any('Open World Legendary' in v for v in groups):
        return impact('Targeted loot now has separate rules for Heroic White Tusk encounters and Legendary open-world enemies. These entries do not give an item-specific drop chance.')
    if any('Schematic' in v for v in groups):
        return impact('Additional schematic pools can be selected by this loot table. A listed pool does not guarantee a schematic.')
    if field=='LootGroup' or category=='Loot table':
        return impact('Which rewards can roll may depend on the updated loot rules. The chance of receiving a specific item remains unknown.','Possible effect')
    if field=='myMaxSelectableDifficulty' and re.fullmatch(r'\w+',b):
        return impact(f'The mission explicitly lists {b} as its highest selectable difficulty here. Other modes can have separate rules.')
    if field=='myNPC' and category=='Bounty':
        return impact('You may face a different enemy variant in this bounty. The NPC change alone does not establish a reward change.','Possible effect')
    if field=='myLootTable' and category=='NPC':
        if b=='LTDRP_NPC_Mission_Named_Final':
            return impact('This enemy now references the named mission final-boss loot table. Its previous drops may have been inherited. No specific reward is guaranteed.')
        return impact('This enemy uses a different loot reference. The actual rewards depend on the selected table and its conditions.','Possible effect')
    if field=='myItemTypeFile' and category=='Reward':
        return impact('The reward points to a different blueprint. Check which recipe you will unlock before claiming it.' if all(PurePosixPath(v).name.startswith('blueprint_') for v in (a,b))
                      else 'The reward points to a different item. The old and new item files are shown below.')
    if field=='myUIName' and fields<={'myUIName','myDescription','myIcon','myToolTipText','include'} and b and len(b)<85:
        return impact(f'Look for “{b}” in the interface. The name change itself does not affect item stats.','Display')
    if field=='myFormula' and a=='NormalCooldown' and b=='VeryLongCooldown':
        return impact('This encounter may take longer to repeat. The exact waiting time is not shown here.','Possible effect')
    if field=='myIsDisplayedInGame' and b=='False':
        return impact('This tip is marked as hidden in the game interface.','Display')
    if field=='myVendorConfig':
        return impact('The vendor points to another configuration. Check the linked inventory before assuming a specific offer changed.','Possible effect')
    if field=='myPresetTalent':
        return impact('A different preset talent is referenced. Its actual bonuses depend on the linked talent definition.','Possible effect')
    if field=='ItemTag':
        return impact('A filter could select this item differently. No specific change to availability or stats was verified.','Unclear')
    if category in ('Cosmetic','Outfit','LoadingTip') or field in ('mySkinTexture','myIcon','mySeasonWrapperIconString','myVideo','myColor1','myColor2','myColor3'):
        return impact('You may see different artwork, colors or preview content. These fields do not establish a gameplay change.','Presentation')
    if field in ('myAudioEvent','myAudioVOEvents'):
        return impact('You may hear different sound or voice cues. No gameplay effect was established.','Possible effect')
    if field in ('myDescription','myDiscoverText','myTitle','myUIName','myInspectInfo'):
        return impact('The displayed information may differ. Text changes alone cannot confirm new gameplay rules.','Presentation')
    return impact('The file changed, but its effect on play could not be determined from these fields.','Unclear')



def xp_rule(raw,obj,c):
    if raw is None or obj.get('typ')!='RewardXP' or not c or c['key']!='myModifier':return
    rows=list(blocks(direct(raw,obj['doc'])))
    scopes=[p for n,s,p in rows if n==c['line'] and s=='myModifier '+c['raw'] and p and p[-1][1].startswith('DifficultyModifier ')]
    if len(scopes)!=1:return
    levels=[s.split()[-1] for n,s,p in rows if p==scopes[0] and s.startswith('myDifficulty ')]
    if len(levels)==1 and levels[0].isalpha():return levels[0]


def numeric(record,raw=None):
    import balance
    obj=record['b'] or record['a']
    cat=obj['category']
    changes=record['changes']
    if not changes:return
    stats={}
    for c in changes:
        if c['channel']!='Base' or not c['a'] or not c['b']:continue
        name,a,b,_=balance.display_change(c,obj.get('uid',''))
        if name in stats:stats[name]=None
        else:stats[name]=(a,b)
    def shift(key):
        a,b=stats[key]
        return f'from {a} to {b}'
    if cat=='Talent':
        if stats.get('Damage / stack') and stats.get('Stack cap'):
            return impact(f"The weapon damage bonus per stack changes {shift('Damage / stack')}. The stack limit changes {shift('Stack cap')}.")
        if stats.get('Hit stacks required') and stats.get('Bonus duration'):
            return impact(f"The number of hit stacks needed to trigger the bonus changes {shift('Hit stacks required')}. Once active, the bonus duration changes {shift('Bonus duration')}.")
        for label,desc in [('Radius with backpack','With the backpack, your disorient radius'),
                            ('Disorient radius','The radius in which you can disorient nearby enemies'),
                            ('With backpack','With the backpack, the share of critical hit damage transferred to each other marked enemy'),
                            ('Damage transferred','The share of critical hit damage transferred to each other marked enemy')]:
            if stats.get(label) and obj.get('uid') in balance.CONTEXT:
                return impact(f'{desc} changes {shift(label)}.')
        if any(c['b'] and c['b']['attr']=='205305C86AF1BE83004ED105955424BB' for c in changes):
            return impact('The talent now defines an EMP burst and mark effects. Check the separate base and PvP values before planning your build.')
    if cat=='Gear Set' and any(c['channel']=='PvP' and not c['a'] and c['b'] and c['b']['attr']=='4F5DDEA254886BEB00003ADA117FFB91' for c in changes):
        return impact('The set now specifies threat per bullet for PvP. That value is separate from your weapon damage.')
    if cat=='Schematic':
        for name,val in stats.items():
            if not val:continue
            if name.startswith('Replacement value '):
                return impact(f"The first changed replacement value goes {shift(name)}. This affects the configured roll for that slot, not every stat on the item.")
            if name in ('Augment Efficiency','Damage to Targets Out of Cover','Critical Hit Damage','Damage to Armor'):
                return impact(f'The schematic changes the {name} value it applies {shift(name)}.')
    if cat=='Exotic':
        for name in ('Critical Hit Damage','Magazine size bonus'):
            if stats.get(name):return impact(f'The {name} bonus on this component changes {shift(name)}.')
    if cat=='Attribute' and stats.get('Health'):
        return impact(f"Enemy health in this profile changes {shift('Health')}. Difficulty scaling and armor can still affect time to defeat.",'Possible effect')
    first=changes[0]
    prev,curr=first['a'],first['b']
    if cat=='Reward' and curr:
        difficulty=xp_rule(raw,obj,curr)
        if difficulty:
            start='is set to'
            if prev and xp_rule(raw,record['a'],prev)==difficulty:
                start=f"changes from {prev['raw']}× to"
            return impact(f"The {difficulty} XP multiplier for this reward {start} {curr['raw']}×. Your final XP also depends on the base amount.")
        if curr['key']=='myMaxTier' and prev and 'myValidInfiniteDifficultyTiers' in first['field']:
            return impact(f"The upper tier for this reward changes from {prev['raw']} to {curr['raw']}. That limit applies to this reward entry only.")
    if cat=='Loot table' and curr:
        if curr['key']=='myDropChancePercentage':
            start=f"changes from {prev['raw']}% to" if prev else 'is set to'
            return impact(f"The roll for “{first['label']}” {start} {curr['raw']}% when its conditions are met. This percentage applies to the group, not a particular item.")
        if curr['key']=='myDropWeight':
            return impact('The selection weight affects which entry can win this loot roll. It is relative to the other eligible entries, so it cannot be read as a percentage.')
    if cat in ('Reward','Loot table'):
        return impact('Reward settings changed. These numbers alone do not tell you how many items you will receive or your chance of a drop.','Unclear')
    return impact('The values changed, but their effect on play depends on how the game uses them.','Unclear')


def for_record(db,record,diff=None,raw=None):
    if diff:return diff['playerImpact']
    if not record or not record.get('a') or not record.get('b'):return
    if record.get('changes'):return numeric(record,raw)
    if not record.get('linked'):return
    import insights
    messages=[]
    for link in record['linked']:
        if not link.get('balance') or set(link['paths'])!={'a','b'}:continue
        info=numeric(insights.item(db,link['k']))
        if info and info['basis']=='Configuration':
            message=link['name']+' — '+info['text']
            if message not in messages:messages.append(message)
    if messages:return impact(' '.join(messages[:2]),'Linked configuration')
    return impact('A linked rule changed. Check its conditions before applying the difference to your build.','Unclear')
