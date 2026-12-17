"""Small, offline report. The complete search stays in the desktop app."""
from branding import report_html
from pathlib import Path
import html,json
from reports import literal

def write_summary(folder,m):
    st=m['stats']
    title=' → '.join(m['labels'])
    num=lambda n:format(n,',')
    keys={'T':'Indexed text','B':'Binary / empty / undecoded','L':'Large binary over 32 MiB','P':'Hash only · certificate or key file','!':'Read error or skipped'}
    types=[[label,*[side.get(k,[0,0])[0] for side in st['kinds']]] for k,label in keys.items()]
    badges=''.join(f'<div><span>{html.escape(label)}</span><b>{num(n)}</b></div>' for label,n in zip(m['states'],st['counts']))
    cells=lambda row: '<tr>'+''.join('<td>'+html.escape(num(v) if type(v)==int else v)+'</td>' for v in row)+'</tr>'
    hits=st.get('reuse',[])
    reuse=f"{sum(x['files'] for x in hits):,} files reused by path, size and modification time · {sum(x['bytes'] for x in hits)/1e9:.2f} GB reused" if hits else ''
    summary=['# .rejuice 0.9.5 · Export comparison','',literal(title),'',m['created'],'',reuse,'' ,
             'Only the selected folders were compared. A path on one side alone cannot verify an in-game release or removal.','',
             '| File status | Paths |','| --- | ---: |',*[f'| {k} | {num(n)} |' for k,n in zip(m['states'],st['counts'])],
             '','| Coverage | A | B |','| --- | ---: | ---: |']
    types.insert(0,['File paths',*m['sizes']])
    summary += [f'| {row[0]} | {num(row[1])} | {num(row[2])} |' for row in types]
    summary+=['',f"{num(st['docs'])} unique text documents indexed. Double-click the comparison in History to view lines, SHA-256 hashes and sources.",'',
              '| Extension | Paths |','| --- | ---: |',*[f"| {literal(ext or '(none)')} | {num(n)} |" for ext,n in st['exts']]]
    (folder/'Findings.md').write_text('\n'.join(summary),encoding='utf-8')
    code="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline';style-src 'unsafe-inline';base-uri 'none'">
<title>.rejuice · Game Files</title><style>
*{box-sizing:border-box}body{background:#0b1118;color:#edf2f7;font:15px/1.45 'Segoe UI',sans-serif;margin:0}
main{width:min(1200px,93%);margin:35px auto}header{border-bottom:1px solid #253140;padding-bottom:17px;font-size:18px;letter-spacing:3px}small,header{color:#63e2c3}h1{font-size:clamp(23px,3vw,36px);margin-bottom:4px}p,span{color:#b4c3d3}p{margin-top:5px}
section,article,.cards>div{background:#141f2b;border:1px solid #263648;border-radius:10px;padding:18px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:22px 0}
.cards b{display:block;font:600 26px 'Segoe UI';margin-top:5px}.cards>div:nth-child(2){border-color:#63e2c3;color:#63e2c3}
.grid{display:grid;grid-template-columns:1.55fr 1fr;gap:14px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:10px 6px;text-align:right;border-bottom:1px solid #263648}td:first-child,th:first-child{text-align:left;overflow-wrap:anywhere}
h2{font-size:19px;margin:0 0 15px}.note{border-left:3px solid #ffab65;padding-left:12px;margin:18px 0}
input{width:100%;font:inherit;padding:10px;color:#eef8ff;border:1px solid #314459;border-radius:5px;background:#0b1118}
.scroll{height:365px;overflow:auto;scrollbar-color:#415166 #111c26}footer{margin-top:16px;color:#a6bacf;font-size:13px}
@media(max-width:800px){.grid{grid-template-columns:100%}td{font-size:12px}section,article{padding:12px}}
</style><main><header><!--REJUICE-MARK-->.rejuice　 /　 GAME FILES　 0.9.5</header>"""
    code+=f"""<h1>{html.escape(title)}</h1><p>{num(sum(st['counts']))} unique paths · {sum(m['bytes'])/1e9:.2f} GB checked · {num(st['docs'])} unique text documents</p><p>{reuse}</p>
<div class="cards">{badges}</div>
<div class="grid"><section><h2>Export coverage</h2><table><tr><th>Content type</th><th>A · Before</th><th>B · After</th></tr>
{''.join(map(cells,types))}</table>
<p class="note">A only and B only refer to the selected folders. .rejuice compares binary files by path and SHA-256 hash.</p>
<small>EXPLORE THE INDEX</small><p>Double-click the comparison in History. Search by name, path, text or UID and select a result to compare both versions.</p></section>
<article><h2>File types · {len(st['exts'])}</h2><input id="q" type="search" placeholder="Search extensions …" aria-label="Extension"><div class="scroll"><table>
{''.join(cells([ext or '(none)',n]) for ext,n in st['exts'])}</table></div></article></div>
<footer>Private index · {m['created']} · {m['id']} · Works offline</footer></main>"""
    code+="""<script>const q=document.querySelector('#q');q.oninput=()=>document.querySelectorAll('article tr').forEach(r=>r.hidden=!r.cells[0].textContent.toLowerCase().includes(q.value.toLowerCase()));</script></html>"""
    (folder/'Rejuice.html').write_text(report_html(code),encoding="utf-8")
