"""Static Hunter definitions. Keep identity, raw values and source lines separate."""
import re
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation,localcontext
from difflib import SequenceMatcher
from layouts import PERCENT

UID=r'[0-9a-fA-F]{32}'
ROOT=re.compile(r'^(\w+)\s+(.+?)\s*<\s*uid\s*=\s*('+UID+r')\s*>')
REF=re.compile(r'\b('+UID+r')\b')
NAMED=re.compile(r'^(?:myUIName|myName|myDisplayName|myHeadingText|myTitle|myTitleText)\s+.*?text\s*=\s*\\"(.*?)\\"',re.M)
SPRITE=re.compile(r'mySpriteId\s*=\s*(-?\d+).*?mySpritesheet\s*=\s*F?\\?"([^"\\]+)')
CATEGORY={'.mgearset':'Gear Set','.mgearbrand':'Brand Set','.mtalent':'Talent','.mtalentrules':'Talent rule',
    '.mloottable':'Loot table','.mreward':'Reward','.mattrib':'Attribute','.mmission':'Mission',
    '.mvendorconfig':'Vendor','.mitem':'Item','.mnpc':'NPC','.mgameschedule':'Schedule',
    '.mskilltier':'Skill tier','.mgameplaymodifier':'Modifier','.mitemgenerationconfiglink':'Item configuration',
    '.mbounty':'Bounty','.mcollectible':'Collectible','.mvanityset':'Outfit','.juice':'Configuration',
    '.mitemgenerationconfigs':'Item configuration','.mskillscriptjuice':'Skill script'}
CORE=tuple(CATEGORY)+('.mpreattachedmoddefinition','.mdict')
VALUE=re.compile(r'^(my\w+)\s+(?:=\s*)?([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?),?$')
IGNORE=re.compile(r'(?:Guid|UID|Id|Index|Sprite|Version|Timestamp|Hash|SortOrder|Color|Texture|Icon|Seed|OffsetX|OffsetY)$',re.I)
UI=re.compile(r'^my(?:UIName|Name|Description|ToolTip|Title|Heading|Icon|Sprite|Texture|Image|Visual|FemaleVisual|MaleVisual|Sound|Audio|DisplayName|Appearance)')
def classify(path,typ,top,text):
    ext='.'+path.rsplit('.',1)[-1].lower()
    if typ=='PrototypeLayout':return 'Schematic'
    if 'Blueprint' in typ or path.split('/')[-1].startswith('blueprint_'):return 'Blueprint'
    if ext=='.mitem':
        if re.search(r'(?m)^\s*ItemTag .* Vanity\s*$',text) or '_mtx_' in path.lower() or '/skin_camo_' in path.lower():return 'Cosmetic'
        if 'Cache' in typ:return 'Cache'
        if re.search(r'(?m)^myIsNamed\s+TRUE$|^myIsNamedItem\s+TRUE$',top) or re.search(r'(?m)^\s*ItemTag .* Named_Item\s*$',text):return 'Named Item'
        if re.search(r'(?m)^myIsExotic\s+TRUE$|^myQuality\s+Exotic$',top):return 'Exotic'
    if ext=='.mgearbrand' and 'gearbrand_set_' in path.lower():return 'Gear set brand'
    return CATEGORY.get(ext,typ or ext)

def describe(path,text):
    declarations=[]
    top=[]
    refs=[]
    for n,line in enumerate(text.splitlines(),1):
        s=line.strip()
        if not s:continue
        if s.startswith('include '):
            dest=s[8:].strip('" ').replace('\\','/')
            if dest:refs.append(('include',dest.lower(),n))
            continue
        decl=ROOT.match(line)
        if decl:declarations.append(decl.groups())
        if line.startswith('\tmy') or line.startswith('    my') or line.startswith('my'):top.append(s)
        if not s.startswith('my') and '=' not in s:continue
        if 'guid =' in s or 'text = ' in s:continue
        for match in REF.finditer(s):
            before=s[:match.start()].rstrip()
            if re.search(r'uid\s*=\s*$',before,re.I) or before.endswith('#'):continue
            val=match.group().upper()
            if val!='0'*32:refs.append((s.split()[0],val,n))
    typ,internal,uid=declarations[0] if declarations else ('',path.rsplit('/',1)[-1].rsplit('.',1)[0],'')
    if len(declarations)!=1:uid=''
    top='\n'.join(top)
    found=NAMED.search(top)
    quoted=re.search(r"^(?:myUIName|myName|myDisplayName|myHeadingText|myTitle)\s+.*?text = '(.*?)', type",top,re.M)
    title=quoted[1] if quoted and (not found or quoted.start()<=found.start()) else (found[1] if found else '')
    title=re.sub(r'<[^>]+>','',title).strip() or internal.strip('"')
    sprite=SPRITE.search(top)
    icon=re.search(r'(?m)^myIcon\s+"?([^"\n]+?)"?$',top)
    quality=re.search(r'(?m)^myQuality\s+(\w+)',top)
    return dict(name=title,internal=internal,uid=uid.upper(),typ=typ,category=classify(path,typ,top,text),
                path=path,roots=len(declarations),quality=quality[1] if quality else '',
                sprite=[int(sprite[1]),sprite[2]] if sprite else None,icon=icon[1] if icon else ''),refs

def values(text):
    """Match nested blocks by stable attribute UID or by their explicit entry name."""
    lines=[(i,l.strip()) for i,l in enumerate(text.splitlines(),1) if l.strip() and not l.lstrip().startswith('include ')]
    root={'name':'','attrs':{},'children':[],'uid':''}
    stack=[root]
    last=''
    invalid=False
    for i,line in lines:
        if line=='{':
            if len(stack)>200:return {},{'Unbalanced braces'}
            name=last if len(stack)>1 else ''
            node={'name':name,'attrs':defaultdict(list),'children':[],'uid':''}
            stack[-1]['children'].append(node)
            stack.append(node)
        elif line=='}':
            if len(stack)==1:invalid=True
            else:stack.pop()
        elif line.startswith('myAttributeUID '):
            stack[-1]['uid']=line.split()[-1].upper()
        elif len(stack)>1:
            match=VALUE.fullmatch(line)
            if match and not IGNORE.search(match[1]) and not REF.fullmatch(match[2]):
                stack[-1]['attrs'][match[1]].append((i,match[2]))
        last=line
    if len(stack)!=1 or invalid:return {},{'Unbalanced braces'}
    result={}
    uncertain=set()
    def descend(node,chain):
        name=node['name']
        attr=node['uid']
        for field,pairs in node['attrs'].items():
            key=' / '.join([*chain,field])
            if len(pairs)!=1 or key in result:
                uncertain.add(key)
                continue
            line,raw=pairs[0]
            try:
                valid=len(raw)<=48 and abs(Decimal(raw).as_tuple().exponent)<=48
            except InvalidOperation:
                valid=False
            if not valid:
                uncertain.add(key)
                continue
            pvp=bool(re.search(r'pvp|ConflictOverride|DarkZoneOverride',' '.join([*chain,field]),re.I))
            label=name.split(' ',1)[-1].strip('"') if ' ' in name else ''
            if label.startswith("New ") or len(label)>108:label=''
            result[key]=dict(raw=raw,line=line,key=field,label=label or field,attr=attr,
                             channel='PvP' if pvp else 'Base',
                             percent=field.startswith('myPercentage') or (attr in PERCENT and field in ('myValue','myValuePvP')))
        freq=Counter((x['uid'],x['name'].split(' ',1)[0]) for x in node['children'])
        for child in node['children']:
            identity=child['name']
            uid=child['uid']
            typ=identity.split(' ',1)[0]
            if uid:identity=typ+' '+uid+(' '+identity if freq[uid,typ]>1 else '')
            descend(child,chain+([identity] if identity else []))
    descend(root,[])
    return result,uncertain

def delta(a,b):
    if not a or not b:return None
    with localcontext() as ctx:
        ctx.prec=200
        d=(Decimal(b['raw'])-Decimal(a['raw']))*(100 if a['percent'] else 1)
        if not d:return '0'
        return ('+' if d>0 else '')+format(d.normalize(),'f')+(' PP' if a['percent'] else '')

def compare_values(x,y):
    a,ua=values(x)
    b,ub=values(y)
    unsafe=ua|ub
    if 'Unbalanced braces' in unsafe:return [],sorted(unsafe)
    # Generated positional entries can shift. Do not infer a balance change from a permutation.
    group=lambda data:[(k,v) for k,v in data.items() if 'PrototypeLayoutReplaceValueEntry' in k]
    l,r=group(a),group(b)
    if [k for k,v in l]!=[k for k,v in r] or (len(l)>1 and
        Counter((v['key'],Decimal(v['raw'])) for k,v in l)==Counter((v['key'],Decimal(v['raw'])) for k,v in r)
        and any(Decimal(v['raw'])!=Decimal(w['raw']) for (_,v),(_,w) in zip(l,r))):
        unsafe.update(k for k,v in l+r)
    changes=[]
    for key in dict.fromkeys([*a,*b]):
        if key in unsafe:continue
        old,new=a.get(key),b.get(key)
        diff=delta(old,new)
        if diff=='0':continue
        spec=new or old
        changes.append(dict(field=key,a=old,b=new,delta=diff,channel=spec['channel'],label=spec['label']))
    return changes,sorted(unsafe)

def analyze(a,b,x,y):
    tags=[];notes=[];changes=[];series=[]
    for side,o in zip('AB',(a,b)):
        if not o:continue
        if o['category']=='Schematic' and not o['quality']:
            notes.append(f'{side} · missing myQuality')
        if o['roots']>1:notes.append(f'{side} · multiple definitions, matched by path')
        if o.get('duplicate'):notes.append(f'{side} · ambiguous UID')
    if a and b:
        if a['path']!=b['path']:tags.append('Moved')
        if a['name']!=b['name']:tags.append('Name')
        if a['sha']!=b['sha']:
            left=[s.strip() for s in x.splitlines() if s.strip()]
            right=[s.strip() for s in y.splitlines() if s.strip()]
            delta_lines=[]
            if len(left)+len(right)<=20000:
                for op,i,j,p,t in SequenceMatcher(None,left,right).get_opcodes():
                    if op!='equal':
                        delta_lines.extend(left[i:j]+right[p:t])
                        for k in right[p:t]:
                            if re.fullmatch(r'my\w+ (?:TRUE|FALSE)',k) and k not in left:series.append(k)
            else:delta_lines=['Large definition']
            if a['roots']<=1 and b['roots']<=1 and (len(x)+len(y))<4000000:
                changes,unsafe=compare_values(x,y)
                if unsafe:notes.append(f'{len(unsafe)} ambiguous field matches skipped')
            if changes:
                tags.append('Numeric changes')
                if b['category'] not in ('Cosmetic','Blueprint','Schedule','Configuration','Attribute','Loot table','Reward','Cache') and any(
                    re.search(r'(?i)Value|Percentage|Damage|Cooldown|Bonus|Duration|Multiplier|MaxStack|Armor|Health|Modifier|Radius|Speed|Critical',v['field'])
                    for v in changes):
                    tags.append('Balance')
            if series:tags.append('New flag')
            other=[s for s in delta_lines if s not in series]
            if any(UI.match(s) for s in other):tags.append('Presentation')
            structural=[s for s in other if not UI.match(s) and not s.startswith('include ') and s not in ('{','}')]
            if any(not VALUE.match(s) for s in structural):tags.append('Structure')
            if not other and not series:tags.append('Format')
            if other and not tags:tags.append('Other')
            if any(s.startswith('include ') for s in other):tags.append('Includes')
        if not tags:tags.append('Unchanged')
    else:tags.append('B only' if b else 'A only')
    if notes:tags.append('Review')
    return dict(tags=tags,notes=notes,changes=changes,series=list(dict.fromkeys(series)))


def details(text):
    """Line evidence for visible text and explicit crafting fields, without inherited defaults."""
    result=[]
    labels={'myBlueprintCategory':'Category','myBlueprintSubCategory':'Recipe type',
            'myCraftedItemQualityOverride':'Quality','myCraftedItem':'Result',
            'myRecipe':'Recipe','myCraftingRecipe':'Recipe','myCraftingCost':'Cost',
            'myCraftedTierRangeMinModifierOverride':'Minimum','myCraftedTierRangeMaxModifierOverride':'Maximum',
            'myCraftedItemAmount':'Quantity','myItem':'Item reference','myIsEnabled':'Enabled'}
    for n,line in enumerate(text.splitlines(),1):
        field,_,value=line.strip().partition(' ')
        label=labels.get(field)
        uid=''
        if field in ('myDescription','myToolTipText','myUIDescription','myDescriptionText','myToolTip','myTalentDescription'):
            m=re.search(r"""(?:^|,\s*)text\s*=\s*(?:\\"(.*?)\\"|'(.*?)')\s*,\s*type""",value)
            if not m:continue
            label='Description'
            value=re.sub('<[^>]*>','',m[1] or m[2] or '').replace(r'\n','\n').replace(r'\"','"')
        elif field=='myCraftedItem':
            value=value.rsplit(' = ',1)[-1]
            found=REF.search(value)
            if found:uid=found[1].upper()
        elif field.startswith('CraftingCondition'):
            label='Condition'
            value=field+' · '+value.strip('"')
        if label and value.strip():
            result.append((label,value.strip(),n,uid))
    return result
