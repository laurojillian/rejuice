"""Offline patch brief. All decisions use this comparison's indexed definitions."""
from branding import report_html
from collections import Counter
from contextlib import closing
from decimal import Decimal
from pathlib import Path
import json,tempfile
import balance,blueprints,engine,insights,keychanges,monitor,player_impact
from lookup import connection

FILE='Patch-Intelligence.html'
PRIORITY=('Critical','High','Medium','Low','Technical')
GEAR={'Gear Set','Brand Set','Named Item','Exotic','Schematic','Talent','Weapon'}
ECONOMY={'Reward','Loot table','Blueprint','Cache','CurrencyDefinition','TieredReward','TieredRewardSet'}
UP={'rate','cap','bonus','limit','duration','radius','radiusBase','radiusTotal','radiusBonus',
    'transfer','transferBase','transferTotal','transferBonus','magazine','crit','amp','allyAmp',
    'maxStacks','empRadius','markTime','markedAmp'}
SLOTS={'Augment Efficiency','Damage to Targets Out of Cover','Critical Hit Damage','Damage to Armor'}


def increase_effect(row,category):
    if category not in GEAR|{'Item','Item configuration'}:return ''
    stat=row['kind']
    if stat not in UP|{'hits'} and not (category=='Schematic' and
            (row['label'] in SLOTS or row['label'].startswith('Replacement value '))):return ''
    return 'Nerf' if stat=='hits' else 'Buff'


def direction(row,category):
    if not row['changed'] or not row['a'] or not row['b']:return ''
    effect=increase_effect(row,category)
    if not effect:return ''
    delta=Decimal(row['b']['display'])-Decimal(row['a']['display'])
    if not delta:return ''
    return 'Buff' if (delta>0)==(effect=='Buff') else 'Nerf'


def model(rows):
    """Only combine unique, complete inputs from the same definition and mode."""
    result=[]
    for mode in ('Base','PvP'):
        group=[v for v in rows if v['mode']==mode]
        freq=Counter(v['kind'] for v in group)
        known={v['kind']:v for v in group if freq[v['kind']]==1 and v['a'] and v['b']}
        for rate,cap in [('rate','cap'),('bonus','limit')]:
            if rate not in known or cap not in known:continue
            def stack(s):
                n=Decimal(known[cap][s]['display'])
                pct=Decimal(known[rate][s]['display'])
                if n!=int(n) or not 0<=n<=100000 or not 0<=pct<=100000:return
                return f'{n:f} × {pct:f}% = {format((n*pct).normalize(),"f")}%'
            before,after=stack('a'),stack('b')
            if before and after:
                result.append(dict(mode=mode,title='At maximum stacks',a=before,b=after,
                                   note='Linear estimate at the cap. Other bonuses, uptime and game limits are excluded.'))
        for base,extra,total,unit in [('transferBase','transferBonus','transferTotal','%'),('radiusBase','radiusBonus','radiusTotal',' m')]:
            if not all(k in known for k in (base,extra,total)):continue
            def combined(side):
                v,m,t=[known[k][side]['display'] for k in (base,extra,total)]
                if Decimal(v)+Decimal(m)==Decimal(t):
                    return f'{v}{unit} + {m}{" pp" if unit=="%" else unit} = {t}{unit}'
                return f'{v}{unit} → {t}{unit}'
            result.append(dict(mode=mode,title='Without → with backpack',a=combined('a'),b=combined('b'),
                        note='Uses the two displayed totals. The backpack modifier is already included.'))
    return result


def numeric_rows(record,raw):
    obj=record['b'] or record['a']
    if not record['changes']:return [],[]
    parts=balance.sections(record,raw,[{},{}])
    rows=[row for part in parts for row in part['rows']]
    result=[]
    for v in rows:
        if not v['changed'] and not v['kind']:continue
        row=dict(label=v['label'],field=v['field'],mode=v['mode'],unit=v['unit'].strip(),changed=v['changed'],
                 kind=v['kind'],direction=direction(v,obj['category']))
        for s in 'ab':
            row[s]=v[s]['display'] if v[s] else None
            row[s+'Line']=v[s]['line'] if v[s] else None
        result.append(row)
    return result,model(rows)


def classify(obj,status,fields,linked,diff):
    cat=obj['category']
    if status in ('Presentation only','Format','Flag only','Moved'):
        return ('Low' if status=='Presentation only' else 'Technical'),status
    if status in ('A only','B only'):
        return ('High' if cat in GEAR else 'Low' if cat in ('Cosmetic','Outfit') else 'Medium' if cat in ECONOMY|{'Mission','Bounty','NPC','Schedule'} else 'Technical'),('New' if status=='B only' else 'A only')
    if linked:return 'High' if cat in GEAR else 'Medium','Linked'
    kinds={r['kind'] for r in fields if r['changed']}
    if cat=='Talent' and any(v['kind'] and v['a'] is None for v in fields) and any(v['kind'] and v['b'] is None for v in fields):
        return 'Critical','Rework candidate'
    moves={v['direction'] for v in fields if v['direction']}
    if moves:return 'High','Mixed' if len(moves)>1 else next(iter(moves))
    if diff and diff['playerImpact']['basis'] in ('Display','Presentation'):return 'Low','Presentation'
    if cat in GEAR or 'threat' in kinds:return 'High','Review'
    if cat in ECONOMY|{'Mission','Bounty','NPC','Schedule','Modifier','Talent rule','Attribute'}:return 'Medium','Review'
    if cat in ('Cosmetic','Outfit','LoadingTip'):return 'Low','Presentation'
    return 'Technical','Review'


def collect(db,raw,stop):
    meta=insights.metadata(raw)
    keychanges.prepare(db,raw,stop)
    clause,args=monitor.where('Key changes','','','','',False)
    keys={r[0] for r in db.execute('select k from objects'+clause,args)}
    entries=[]
    for k,status in db.execute("""select k,status from objects
          where status!='Unchanged' or k in (select k from linked) order by name collate nocase,k"""):
        engine.check(stop)
        r=insights.item(db,k)
        obj=r['b'] or r['a']
        diff=keychanges.evidence(db,raw,k,r) if status=='Other change' else None
        if status=='Flag only' and obj['category']=='Schematic' and 'myIsDestroyableFlag FALSE' in r['series']:
            diff=keychanges.explain(db,raw,r)
        info=player_impact.for_record(db,r,diff,raw)
        fields,models=numeric_rows(r,raw)
        links=[dict(key=l['k'],name=l['name'],both=set(l['paths'])=={'a','b'}) for l in r.get('linked',[])]
        priority,kind=classify(obj,status,fields,links,diff)
        if not info:
            if status=='B only':text='Recorded only in B. Availability in the game still needs confirmation.'
            elif status=='A only':text='Missing from B. Check coverage and renamed definitions before inferring removal.'
            else:text='Review the technical differences before inferring a gameplay effect.'
            info=player_impact.impact(text,'Unclear')
        cat=blueprints.set_type(obj) or obj['category']
        topics=[cat]
        if cat in ECONOMY:topics.append('Loot & economy')
        if cat in ('Schedule','Mission','Bounty','NPC','Modifier') or 'event' in obj['internal'].lower():topics.append('Events & activities')
        if cat in GEAR or obj['typ']=='WeaponItem':topics.append('Gear & talents')
        if cat in ('Outfit','Cosmetic'):topics.append('Cosmetics')
        if obj['typ']=='WeaponItem':topics.append('Weapon')
        evidence=[]
        if diff:
            for v in diff['changes'][:12]:
                evidence.append(dict(label=v['label'],field=v['field'],a=keychanges.display(v,'a'),b=keychanges.display(v,'b')))
        entries.append(dict(key=k,name=r.get('displayName') or obj['name'],alias=obj['name'],category=cat,
            topics=topics,priority=priority,kind=kind,status='Linked changes' if status=='Unchanged' else status,
            isKey=k in keys,impact=info,models=models,fields=fields,links=links,
            notes=list(dict.fromkeys(r['notes']+(diff['notes'] if diff else [])+r['series'])),
            finding=diff['summary'] if diff else '',evidence=evidence,evidenceCount=len(diff['changes']) if diff else 0,
            paths={s:r[s]['path'] for s in 'ab' if r[s]}))
    entries.sort(key=lambda e:(PRIORITY.index(e['priority']),not e['isKey'],e['name'].casefold()))
    return dict(version='0.9.3',run=meta['id'],labels=meta['labels'],created=meta['created'],
                recurring=[list(v) for v in monitor.series(db)],counts=meta['stats']['counts'],reuse=meta['stats'].get('reuse',[]),entries=entries)


def write(folder,stop):
    engine.check(stop)
    folder=Path(folder)
    with closing(insights.open_cache(folder)) as db,connection(folder/'Index.sqlite3',stop) as raw:
        report=collect(db,raw,stop)
    template=Path(__file__).with_name('patch.html').read_text('utf-8-sig')
    script=Path(__file__).with_name('patch_notes.js').read_text('utf-8-sig')
    packet=json.dumps(report,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    page=report_html(template).replace('__MATCHER__',script).replace('__REPORT__',packet)
    path=folder/FILE
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        draft=Path(temp)/FILE
        draft.write_text(page,'utf8')
        engine.check(stop)
        draft.replace(path)
    return path
