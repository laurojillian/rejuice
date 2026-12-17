"""Build a self-contained balance view from the selected comparison."""
from branding import report_html
from decimal import Decimal
from pathlib import Path
import base64
import io
import json
import re
import tempfile
import definitions
import insights
import monitor
import previews
from lookup import direct

# Recognize semantics by stable attribute IDs, never by a localized item title.
# A talent can reuse the base attribute for an additive backpack modifier.
# Use the containing definition as well as the attribute to distinguish the two.
APEX_PREDATOR='346395BC5EE9BDD60003B025550D7CA9'
OVERWHELMING='346395BC5EE9D4DD0005C5CB98A4771B'
CROWD_CONTROL='346395BC5C94D0FD000631CADE63B7A1'
CRITICAL_MEASURES='346395BC5DEE21710003B7C1172C30DC'
DISORIENT='346395BC5EE9C4A40003C80134414A8A'
MARK_DAMAGE='346395BC5C98D5040003604F3BADF7D4'
CONTEXT={
    APEX_PREDATOR:("Hunter's Fury · 4-piece talent","How far disorient spreads after a weapon kill on a debuffed enemy."),
    OVERWHELMING:("Hunter's Fury · Backpack talent","Disorient radius on Apex Predator kills. The first two values are shown in the tooltip."),
    CROWD_CONTROL:("Negotiator's Dilemma · 4-piece talent","Share of critical hit damage transferred to each other marked enemy."),
    CRITICAL_MEASURES:("Negotiator's Dilemma · Backpack talent","Crowd Control damage to other marked enemies. The tooltip shows the values without and with the backpack."),
}
BACKPACK_FIELDS={
    (OVERWHELMING,DISORIENT):('radiusBonus','Extra radius',' m'),
    (CRITICAL_MEASURES,MARK_DAMAGE):('transferBonus','Backpack modifier','%'),
}
FIELDS = {
    DISORIENT:('radius','Disorient radius',' m'),
    '346395BC5EE9D37B0005C3C6E71F5D95':('radiusBase','Radius without backpack',' m'),
    '346395BC5EE9D37B0005C3C723E53AC7':('radiusTotal','Radius with backpack',' m'),
    MARK_DAMAGE:('transfer','Damage transferred','%'),
    '346395BC5DEE22830003D9C02412D4D1':('transferBase','Without backpack','%'),
    '346395BC5DEE22830003D9C152CEAA5F':('transferTotal','With backpack','%'),
    '19373B006A0583510003CB01E088B07E':('amp','Damage amplification','%'),
    '19373B006A0583510003CB0266D53F0F':('allyAmp','Ally mark amplification','%'),
    '19373B006A0583510003CAFF29C1CE7D':('maxStacks','Maximum stacks',''),
    '205305C86AF1BE83004ED105955424BB':('empRadius','EMP burst radius',' m'),
    '205305C86AF1BE83004ED106372E815F':('markTime','Mark duration',' s'),
    '205305C86AF314790021441D876D4196':('markedAmp','Damage to marked enemies','%'),
    '4F5DDEA254886BEB00003ADA117FFB91':('threat','Threat per bullet','%'),
    '43A2C97052209A23000004DD71A770C1':('magazine','Magazine size bonus',''),

    'CA8A359B6A9016E6000387244B13F99F': ('hits','Hit stacks required',''),
    'CA8A359B6A90178100038727EC7D8A63': ('duration','Bonus duration',' s'),
    'CA8A359B6A90178100038726C728C838': ('bonus','Weapon Damage per bonus stack','%'),
    'CA8A359B6A9017810003872519248438': ('limit','Bonus stack cap',''),
    '19373B006A7B034500158DE094F1125B': ('rate','Damage / stack','%'),
    '19373B006A7B034500158DE16DDFEA18': ('cap','Stack cap',''),
    '4F5DDEA253EB6DD100001F292673DC62': ('crit','Critical Hit Damage','%'),
}
NAMES = {'43A2C97052209A23000004CDD0FB54EC':'Weapon Damage',
         'F34855CA5BC757B600057D6FB9386EA1':'Skill Damage',
         '3797E3755BAE97C30002BED1E9D83E8B':'Weapon Handling',
         '5D312600585001E10000A3345EA4FF51':'Hazard Protection'}
MAX_ITEMS=60


def dictionaries(db, raw):
    result=[{},{}]
    for k, in db.execute("""select k from objects where name in ('_bonus_dictionary','talent_dictionary','attribute_dictionary','player_skill_dictionary')
                             and category='.mdict'"""):
        record=insights.item(db,k)
        for i,s in enumerate('ab'):
            if not record[s]:continue
            doc=direct(raw,record[s]['doc'])
            current=None
            for line,rawline in enumerate(doc.splitlines(),1):
                field=rawline.strip()
                if field.startswith('AttributeDefinition '):
                    m=definitions.ROOT.match(field)
                    if m:
                        uid=m[3].upper()
                        current=dict(path=record[s]['path'],line=line,name='',unit='')
                        result[i][uid]=current if uid not in result[i] else None
                elif current and field=='}':
                    current=None
                elif current and field.startswith('myBonusType '):
                    current['unit']=field.split()[-1]
                elif current and field.startswith('myUIName '):
                    m=definitions.NAMED.match(field)
                    if m:current['name']=m[1]
    return result


def numeric(v,unit):
    if not v:return None
    d=Decimal(v['raw'])
    if unit=='%':d*=100
    return dict(raw=v['raw'],line=v['line'],value=float(d),display=format(d.normalize(),'f') if d else '0')


def field_row(key,a,b,types,owner=''):
    spec=b or a
    attr=spec['attr']
    evidence=[t.get(attr) for t in types]
    label=spec['label']
    if label=='myValue' and attr:label='Attribute '+attr[:8]
    label=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',label.replace('_',' '))
    unit='%' if spec['percent'] else ''
    if attr and spec['key'] in ('myValue','myValuePvP'):
        if all(evidence) and evidence[0]['unit']==evidence[1]['unit']=='Percentage':unit='%'
        if evidence[1] and evidence[1]['name']:label=evidence[1]['name']
        if attr in NAMES:label,unit=NAMES[attr],'%'
    kind,label,unit=FIELDS.get(attr,('',label,unit)) if spec['key']=='myValue' else ('',label,unit)
    if spec['key']=='myValue' and (owner,attr) in BACKPACK_FIELDS:
        kind,label,unit=BACKPACK_FIELDS[owner,attr]
    if 'PrototypeLayout' in key:
        kind=''
        names={'1EAD79866AB4D86A0003DB42D79B6D55':'Augment Efficiency',
               '5D31260057343AFB000096DB6D9D0179':'Damage to Targets Out of Cover',
               '4F5DDEA253EB6DD100001F292673DC62':'Critical Hit Damage',
               '5D4179F15BF55AD400032C6E0119EB78':'Damage to Armor'}
        label=names.get(attr,label)
        if attr in names:unit='%'
        slot=re.search(r'PrototypeLayoutReplaceValueEntry .*?\((\d{1,6})\)',key)
        if slot:label=f'Replacement value {int(slot[1])+1}'
    return dict(kind=kind,field=key,label=label,unit=unit,mode=spec['channel'],types=evidence,
                a=numeric(a,unit),b=numeric(b,unit),changed=definitions.delta(a,b)!='0')


def display_change(change,owner=''):
    """Keep the original raw fields intact for line-level inspection and JSON."""
    a,b=change['a'],change['b']
    row=field_row(change['field'],a,b,[{},{}],owner)
    def display(v):
        return v['display']+row['unit'] if v else '—'
    diff=change['delta']
    if not a or not b:
        diff='added' if b else 'removed'
    elif row['unit']=='%':
        diff=definitions.delta(dict(a,percent=True),b)
    elif row['unit']:
        diff+=row['unit']
    return row['label'],display(row['a']),display(row['b']),diff


def sections(record,raw,types,paths=None):
    """Keep ambiguous and one-sided references out of simulations."""
    obj=record['b'] or record['a']
    source={s:{k:record[s][k] for k in ('path','sha','uid')} for s in 'ab' if record[s]}
    base=dict(title=obj['name'],category=obj['category'],paths=paths or {},source=source)
    if obj['uid'] in CONTEXT:
        base['context'],base['explanation']=CONTEXT[obj['uid']]
    if paths and len(paths)!=2:
        return [dict(base,rows=[],note='Reference recorded on one side only. Inspect the source before comparing values.')]
    if obj['category']=='Talent' and all(record[s] for s in 'ab'):
        details=[definitions.details(direct(raw,record[s]['doc'])) for s in 'ab']
        lines=[[n for label,text,n,_ in fields if label=='Description' and '+1 Skill Tier' in text] for fields in details]
        if all(len(l)==1 for l in lines):base['tierLines']=[l[0] for l in lines]
    changed={x['field'] for x in record['changes']}
    excluded=set()
    if obj['category']=='Schematic' and all(record[s] for s in 'ab'):
        if any('ambiguous field matches' in note for note in record['notes']):
            _,unsafe=definitions.compare_values(*(direct(raw,record[s]['doc']) for s in 'ab'))
            excluded.update(unsafe)
    tiers={}
    table={}
    groups={}
    if obj['category'] in ('Gear Set','Talent','Exotic','Named Item','Item','Schematic') and all(record[s] and record[s]['roots']==1 for s in 'ab'):
        for s in 'ab':
            text=direct(raw,record[s]['doc'])
            if len(text)>1500000:continue
            vals,unsafe=definitions.values(text)
            for k,v in vals.items():
                if k in unsafe or k in excluded:continue
                if v['key']=='myRequiredNumberOfItems' and v['raw'].isdigit() and len(v['raw'])<3:
                    tiers[k.rsplit(' / ',1)[0]]=int(v['raw'])
                if obj['category']=='Schematic' and 'PrototypeLayout' in k and v['key'] in ('myValue','myValuePvP','myPercentage','myPercentagePvP'):
                    table.setdefault(k,{})[s]=v
                if k in changed or (v['key']=='myValue' and (v['attr'] in FIELDS or obj['category']=='Gear Set')):
                    table.setdefault(k,{})[s]=v
    for change in record['changes']:
        table[change['field']]=change
    for key,pair in table.items():
        a,b=pair.get('a'),pair.get('b')
        if key not in changed and (not a or not b or definitions.delta(a,b)!='0'):continue
        row=field_row(key,a,b,types,obj['uid'])
        m=re.search(r'GearSetUnlock "?(\d+) items? equipped',key)
        tier=next((v for prefix,v in tiers.items() if key.startswith(prefix+' / ')),int(m[1]) if m else 0)
        groups.setdefault(tier,[]).append(row)
    result=[]
    for tier,rows in groups.items():
        if obj['category']=='Schematic':
            rows.sort(key=lambda v:not v['changed'])
        result.append(dict(base,tier=tier,rows=rows,note=''))
    if paths and not result:
        result.append(dict(base,rows=[],note='Linked definition changed. No reliable numeric match.'))
    return result


class Report:
    def __init__(self,db,raw,sources,quick=False):
        self.db=db
        self.raw=raw
        self.sources=sources
        self.types=[{},{}] if quick else dictionaries(db,raw)
        self.icons={}

    def icon(self,record):
        for i in (1,0):
            s='ab'[i]
            obj=record[s]
            if not obj or not (obj['icon'] or obj['sprite']):continue
            key=obj['sha']
            if key in self.icons:return key
            try:
                pic,_=previews.preview(self.raw,self.sources[i],s,obj,280)
                if pic:
                    buf=io.BytesIO()
                    pic.save(buf,format='PNG')
                    self.icons[key]='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
                    return key
            except (OSError,ValueError,ImportError,KeyError,OverflowError):
                continue
        return ''

    def pieces(self,obj):
        pieces=[]
        for line in direct(self.raw,obj['doc']).splitlines():
            match=re.match(r'^\s*Item\s+"?(\w+)"?\s+<[^>]+>\s*=\s*.+\s+([a-fA-F0-9]{32})\s*$',line)
            if not match:continue
            part=insights.item(self.db,'u:'+match[2].upper())
            if part and part['b']:
                pieces.append(dict(slot='Backpack' if match[1]=='Back' else match[1],
                                   title=part['b']['name'],icon=self.icon(part)))
            if len(pieces)>=12:break
        return pieces

    def entry(self,key,record=None):
        record=record or insights.item(self.db,key)
        obj=record['b'] or record['a']
        sections_here=sections(record,self.raw,self.types)
        parts=self.pieces(obj) if self.db and obj['category']=='Gear Set' and record['b'] else []
        for link in record.get('linked',[]):
            target=insights.item(self.db,link['k'])
            if not target:continue
            linked=sections(target,self.raw,self.types,link['paths'])
            for part in linked:
                part['icon']=self.icon(target)
                if obj['typ'] in ('AppearanceItem','BundleItem'):
                    part['note']='This linked record is a member of a collection. Open it separately to model its effect.'
                    for row in part['rows']:row['kind']=''
                if obj['category']=='Gear Set' and 'b' in link['paths']:
                    step=link['paths']['b'][0]
                    if step['field']=='Talent':
                        before=direct(self.raw,obj['doc']).splitlines()[:step['line']]
                        hits=re.findall(r'myRequiredNumberOfItems\s+(\d+)\b','\n'.join(before))
                        if hits:part['tier']=int(hits[-1])
            sections_here.extend(linked)
        if not sections_here:return None
        same=bool(record['a'] and record['b'] and record['a']['sha']==record['b']['sha'])
        kind='Weapon' if obj['typ']=='WeaponItem' else obj['category']
        return dict(key=key,name=obj['name'],internal=obj['internal'],kind=kind,category=obj['category'],
                    icon=self.icon(record),pieces=parts,sections=sections_here,same=same,
                    notes=record['notes'],parent={s:record[s]['path'] for s in 'ab' if record[s]})

    def render(self,selected,mode='',section=None):
        total,rows=monitor.objects(self.db,'Balance',limit=MAX_ITEMS)
        keys=list(dict.fromkeys([selected]+[r['k'] for r in rows]))[:MAX_ITEMS]
        entries=[entry for k in keys if (entry:=self.entry(k))]
        if not entries or entries[0]['key']!=selected:raise ValueError('No comparable fields')
        return self.page(entries,mode,total,section)

    def page(self,entries,mode,total,section=None):
        meta=insights.metadata(self.raw)
        payload=dict(items=entries,icons=self.icons,labels=meta['labels'],mode=mode,total=total,section=section)
        # Inline data is never executable markup, including titles and labels from user input.
        data=json.dumps(payload,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
        return report_html(Path(__file__).with_name('balance.html').read_text('utf8')).replace('__DATA__',data)


def write(folder,html,filename='Balance.html'):
    path=Path(folder)/filename
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        file=Path(temp)/path.name
        file.write_text(html,'utf8')
        file.replace(path)
    return path
