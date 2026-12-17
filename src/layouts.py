"""Structured evidence from textual Hunter PrototypeLayout exports."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import re

VERSION = "0.1.0"
PERCENT = {"1EAD79866AB4D86A0003DB42D79B6D55","5D31260057343AFB000096DB6D9D0179",
           "4F5DDEA253EB6DD100001F292673DC62","5D4179F15BF55AD400032C6E0119EB78"}
UID = r"[a-fA-F0-9]{32}"

def parse(text):
    lines = text.splitlines()
    def one(pattern, required=True):
        hits = re.findall(pattern, text, re.M)
        if not hits and not required:
            return None
        if len(hits)!=1:
            raise ValueError("Incomplete or ambiguous definition")
        return hits[0]
    uid = one(r"^[ \t]*PrototypeLayout[ \t]+.*?\buid=("+UID+r")\s*>").upper()
    name = one(r'^[ \t]*myUIName .*?text = \\"(.*?)\\"')
    kind = one(r'^[ \t]*myLayoutType[ \t]+(\w+)')
    def prop(key):
        return one(r"^[ \t]*"+key+r"[ \t]+([^\r\n]+)",False)
    depth, entry, blocks = 0, None, []
    for line, raw in enumerate(lines,1):
        s = raw.strip()
        if s=="{":
            depth+=1
            continue
        if s=="}":
            depth-=1
            if depth<0:
                raise ValueError("Unexpected brace")
            if entry is not None and depth==entry['depth']:
                entry=None
            continue
        m=re.fullmatch(r'PrototypeLayout(AddAttribute|ReplaceAttribute|ReplaceValue)Entry\s+(.+)',s)
        if m:
            if entry is not None:
                raise ValueError("Nested entry")
            entry=dict(mode=m[1],label=m[2].strip('"'),depth=depth,attr="",fields={})
            blocks.append(entry)
            continue
        if s.startswith('PrototypeLayout') and 'Entry ' in s:
            raise ValueError(f"Unknown block on line {line}")
        if s.startswith('myAttributeUID'):
            m=re.fullmatch(r'myAttributeUID\s+('+UID+r')',s)
            if not m or not entry or entry["attr"]:
                raise ValueError(f"Ambiguous attribute on line {line}")
            entry['attr']=m[1].upper()
        if not s.startswith(('myValue','myPercentage')):
            continue
        m=re.fullmatch(r'(my(?:Value|Percentage)(?:PvP)?)\s+(\S+)',s)
        if not entry or not m or m[1] in entry['fields'] or depth!=entry['depth']+1:
            raise ValueError(f"Ambiguous effect on line {line}")
        try:
            n=Decimal(m[2])
            if not n.is_finite() or len(m[2])>48 or abs(n.as_tuple().exponent)>48:
                raise InvalidOperation
        except InvalidOperation:
            raise ValueError(f"Invalid number on line {line}") from None
        entry['fields'][m[1]]=(m[2],line)
    if depth or entry is not None or not any(l.strip()=='{' for l in lines):
        raise ValueError("Unbalanced braces")
    counts=Counter((b['mode'],b['attr']) for b in blocks)
    values,order={},[]
    for b in blocks:
        mode,attr,label=b['mode'],b['attr'],b['label']
        if not b['fields'] or (not attr and mode!="ReplaceValue"):
            raise ValueError("Entry missing a value or attribute")
        if mode=="ReplaceValue":
            order.append(label)
            identity=label
            title=f"Replacement value {len(order)}"
        else:
            identity=attr+('/'+label if counts[mode,attr]>1 else '')
            title=label
        for key,(raw,line) in b['fields'].items():
            field=f'{mode}/{identity}/{key}'
            if field in values:
                raise ValueError("Ambiguous entry ID")
            values[field]=dict(line=line,raw=raw,label=title,key=key,attr=attr,
                               pct=key.startswith("myPercentage") or attr in PERCENT)
    return dict(uid=uid,name=name,kind=kind,quality=prop('myQuality'),flag=prop('myIsDestroyableFlag'),
                icon=prop('myIcon'),sprite=prop('myIconSprite'),values=values,order=order,
                tags=re.findall(r'^[ \t]*ItemTag .+? (\S+)[ \t]*\r?$',text,re.M))

def linediff(old,new,limit=120):
    result=[]
    # Work on bounded inputs only. The caller labels truncated evidence.
    for op,i,j,p,q in SequenceMatcher(None,old,new,autojunk=True).get_opcodes():
        if op!="equal":
            result.extend([l+1,None,old[l][:650]] for l in range(i,min(j,i+limit+1)))
            result.extend([None,l+1,new[l][:650]] for l in range(p,min(q,p+limit+1)))
        if len(result)>limit:
            break
    return result[:limit],len(result)>limit or any(len(l)>650 for l in old+new)

def compare(a,b):
    """Never collapse colliding object IDs. An ambiguous pair gets no numeric verdict."""
    groups=defaultdict(lambda:[[],[]])
    for side,files in enumerate((a,b)):
        for path,f in files.items():
            if 'object' in f:
                obj=f['object']
                groups[obj['uid']][side].append(dict(obj,path=path,sha=f['sha'],lines=f['lines']))
    rows=[]
    for uid,(left,right) in sorted(groups.items()):
        duplicate=max(len(left),len(right))>1
        pairs=([(x,None) for x in left]+[(None,y) for y in right] if duplicate
               else [(next(iter(left),None),next(iter(right),None))])
        for x,y in pairs:
            pair=bool(x and y)
            v,w=(x or {}).get('values',{}),(y or {}).get('values',{})
            # A generated index may refer to another slot after an insertion or a permutation.
            unstable=bool(pair and x['order']!=y['order'])
            repl=lambda vals: Counter((f['key'],Decimal(f['raw'])) for k,f in vals.items() if k.startswith('ReplaceValue/'))
            if pair and len(x['order'])>1 and repl(v)==repl(w):
                unstable |= any(k.startswith('ReplaceValue/') and
                                (k not in w or Decimal(f['raw'])!=Decimal(w[k]['raw'])) for k,f in v.items())
            changed=[]
            if pair:
                for k in dict.fromkeys([*v,*w]):
                    if unstable and k.startswith("ReplaceValue/"):
                        continue
                    if k not in v or k not in w or Decimal(v[k]['raw'])!=Decimal(w[k]['raw']):
                        changed.append(k)
            diff,cut=linediff((x or {}).get('lines',[]),(y or {}).get('lines',[]))
            rows.append(dict(uid=uid,a=x,b=y,changed=changed,diff=diff,cut=cut,
                duplicate=duplicate,uncertain=unstable,position=bool(len((y or x)['order'])>1),
                flag=pair and x['flag'] is None and y['flag']=='FALSE',
                flagChange=pair and x['flag']!=y['flag'],
                icon=pair and x['icon']!=y['icon'],sprite=pair and x['sprite']!=y['sprite'],
                missing=any(r and r['quality'] is None for r in (x,y)),
                moved=pair and x['path']!=y['path'],modified=pair and x['sha']!=y['sha']))
    return rows
