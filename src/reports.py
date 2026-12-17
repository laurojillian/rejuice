"""Self-contained reports, no requests or external dependencies."""
from branding import report_html
from pathlib import Path
import json, html, re
from decimal import Decimal, localcontext

HERE=Path(__file__).resolve().parent

def number(n):
    v=format(n,'f')
    if '.' in v:
        v=v.rstrip('0').rstrip('.')
    return v

def displays(row):
    x,y=[(row[k] or {}).get('values',{}) for k in ('a','b')]
    row['deltas']={}
    with localcontext() as ctx:
        ctx.prec=200
        for key in dict.fromkeys([*x,*y]):
            a,b=x.get(key),y.get(key)
            for v in (a,b):
                if v:
                    v['show']=number(Decimal(v['raw'])*(100 if v['pct'] else 1))+(' %' if v['pct'] else '')
            if not (a and b) or row['uncertain'] and key.startswith('ReplaceValue/'):
                continue
            start=Decimal(a['raw'])
            delta=Decimal(b['raw'])-start
            sign='+' if delta>0 else ''
            row['deltas'][key]=dict(
                direction=int(delta>0)-int(delta<0),
                text=sign+number(delta*(100 if a['pct'] else 1))+(' PP' if a['pct'] else ''),
                rel=sign+number(round(delta/abs(start)*100,2))+' %' if start else None)

def literal(s):
    # Disallow Markdown links and HTML in any imported string.
    return re.sub(r'([\\\x60*_[\]()|!#~])',r'\\\1',html.escape(str(s).replace('\n',' ').replace('\r',' ')))

def markdown(meta,rows,files):
    s=meta['stats']
    yield '# .rejuice · Private file comparison\n'
    yield ' → '.join(map(literal,meta['labels']))+'  '
    yield f"{meta['created']} · {meta['profile']} · Parser {meta['parser']}\n"
    yield 'The labels are user supplied. A only and B only describe the selected exports. In-game availability is unconfirmed.\n'
    yield '## File summary\n'
    yield f"A {meta['sizes'][0]:,} · B {meta['sizes'][1]:,}  "
    yield ' · '.join(f"{n} {v:,}" for n,v in zip(meta['states'],s['counts']))+'\n'
    yield f"{s['errors']} file or format errors · {s['ambiguous']} ambiguous matches\n"
    yield '## Schematics\n'
    yield f"{s['pairs']} pairs · {s['effects']} with changes across {s['fields']} effect fields, including {s['pvp']} explicit PvP.  "
    yield f"{s['flags']} new FALSE flags · {s['icons']} myIcon changes · {s['missing']} missing explicit quality on at least one side.\n"
    for r in rows:
        a,b=r['a'],r['b']
        if not (r['changed'] or r['missing'] or r['icon'] or r['sprite'] or r['moved'] or r['uncertain'] or r['duplicate'] or not a or not b):
            continue
        yield '### '+literal((b or a)['name'])+'\n'
        yield r['uid']+'\n'
        for side,d in zip('AB',(a,b)):
            if d:
                yield f"- {side} · {literal(d['path'])} · SHA-256 {d['sha']}"
                if d['quality'] is None:
                    yield f"- {side} · missing myQuality"
        if r['duplicate'] or r['uncertain']:
            yield '- Ambiguous match. Check the raw data.'
        if r['position']:
            yield '- Multiple replacement values. Check the entry IDs.'
        for k in ('icon','sprite','flag'):
            if a and b and a[k]!=b[k]:
                yield f"- {k} · {literal(a[k]) if a[k] is not None else 'missing'} → {literal(b[k]) if b[k] is not None else 'missing'}"
        for k in r['changed']:
            l,h=a['values'].get(k),b['values'].get(k)
            def value(v):
                return f"Line {v['line']} · {literal(v['raw'])} ({v['show']})" if v else 'missing'
            yield f"- {literal((h or l)['label'])} · {literal(k)} · {value(l)} → {value(h)}"
        yield ''
    yield '## File differences and errors\n'
    for f in files:
        if f['state'] or any(f.get(k,{}).get('error') for k in ('a','b')):
            yield f"- {meta['states'][f['state']]} · {literal(f['path'])}"
            for k in ('a','b'):
                if k in f:
                    yield f"  - {k.upper()} · {f[k]['sha'] or 'no hash'} {literal(f[k]['error'])}"

def write(folder,meta,rows,files,roots=None,stop=None):
    import definitions,engine,previews
    bank=previews.IconBank(None,dict(zip('ab',roots or ())),128)
    icons=bank.images
    for r in rows:
        if stop is not None:engine.check(stop)
        displays(r)
        for side in 'ab':
            obj=r[side]
            if not obj or not roots:continue
            # Keep raw field strings for the evidence view. Resolve each side separately.
            sprite=definitions.SPRITE.search(obj['sprite'] or '')
            ref=dict(icon=(obj['icon'] or '').strip('"'),
                     sprite=(int(sprite[1]),sprite[2]) if sprite and len(sprite[1])<=11 else None)
            obj['art']=bank.add(side,ref)
    template=(HERE/'report.html').read_text(encoding='utf-8')
    js=(HERE/'report.js').read_text(encoding='utf-8')
    payload=json.dumps(dict(meta,icons=icons,rows=rows,files=files),ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    (folder/'Rejuice.html').write_text(report_html(template).replace('/*APP*/',js).replace('/*DATA*/null',payload),encoding='utf-8')
    (folder/'Findings.md').write_text('\n'.join(markdown(meta,rows,files))+'\n',encoding='utf-8')
