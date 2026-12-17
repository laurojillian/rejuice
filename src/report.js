'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const get=r=>r.b||r.a, keys=r=>[...new Set([...Object.keys(r.a?.values||{}),...Object.keys(r.b?.values||{})])];
const vals=(r,k)=>[r.a?.values[k],r.b?.values[k]],show=v=>v?.show??'–';
const delta=(r,k)=>{
 const d=r.deltas[k];
 return d?'<span class="'+(d.direction>0?'up':d.direction<0?'down':'muted')+'">'+esc(d.text)+'</span>':'–';
};
const icon=d=>d?.art && Object.hasOwn(data.icons,d.art)?'<img alt="" class="ico" src="'+data.icons[d.art]+'">':'';
const differentArt=r=>Boolean(r.a?.art && r.b?.art && r.a.art!==r.b.art);
function iconPair(r){
 if(!r.a || !r.b || (r.a.art===r.b.art && !r.icon && !r.sprite))return '';
 return '<div class="art-pair">'+['a','b'].map(s=>'<div><small>'+s.toUpperCase()+' · '+esc(data.labels[s==='a'?0:1])+'</small>'+
  (icon(r[s])||'<span class="muted">No preview</span>')+'</div>').join('')+'</div>';
}
const stats=data.stats,fmt=n=>n.toLocaleString('en-US'),abbr=p=>p.split('/').pop();
const issue=f=>!!(f.a?.error||f.b?.error);
const objects=data.rows.sort((a,b)=>get(a).name.localeCompare(get(b).name,'en'));
const sets=[objects,data.files];
const names=['Schematics','Files'];
const tabs=[
 [['Effect values',r=>r.changed.length],['Flag changed',r=>r.flagChange],['Icon / Sprite',r=>r.icon||r.sprite||differentArt(r)],
  ['Missing quality',r=>r.missing],['Moved',r=>r.moved],['One side only',r=>!r.duplicate&&!r.uncertain&&(!r.a||!r.b)],
  ['Ambiguous UID or order',r=>r.duplicate||r.uncertain],['All entries',()=>true]],
 [['Differences',f=>f.state!==0||issue(f)],['Changed',f=>f.state===1],['B only',f=>f.state===3],
  ['A only',f=>f.state===2],['Error',issue],['Unchanged',f=>f.state===0],['All paths',()=>true]]
];
const filetype=f=>abbr(f.path).includes('.')?'.'+f.path.split('.').pop().toLowerCase():'No extension';
const haystacks=[
 objects.map(r=>[r.uid,...[r.a,r.b].filter(Boolean).flatMap(d=>[d.name,d.kind,d.path,...d.tags,...Object.keys(d.values),...Object.values(d.values).map(v=>v.label)])].join(' ').toLowerCase()),
 data.files.map(f=>[f.path,f.a?.uid,f.b?.uid,f.a?.sha,f.b?.sha,f.a?.error,f.b?.error].join(' ').toLowerCase())
];
const pageSize=50;
let tab=0,mode=0,page=0,current=null,matches=[];
const trail=[];
$('profile').textContent=data.profile;
$('pair').innerHTML=data.labels.map((v,i)=>'<div><span class="label">'+(i?'B · After':'A · Before')+'</span><b>'+esc(v)+'</b><small>'+fmt(data.sizes[i])+' paths</small></div>').join('<span class="up">→</span>');
$('subtitle').textContent=fmt(stats.counts[1])+' files changed  ·  '+stats.pairs+' UID pairs  ·  '+stats.fields+' changed effect fields  ·  '+stats.pvp+' explicit PvP';
$('stamp').textContent=data.created.replace('T',' ')+' · Parser '+data.parser;
if(stats.errors||stats.ambiguous||!stats.pairs){
 $('audit').className='notice';
 $('audit').textContent=stats.errors+' file or format errors · '+stats.ambiguous+' ambiguous matches. '+(!stats.pairs?'No unique Schematic pairs. ':'')+'Check coverage. Single-sided paths refer only to these exports.';
}
function setTab(t,m=null,selection=null){
 tab=t;
 mode=m??(tab?(data.files.some(tabs[1][0][1])?0:6):(stats.effects?0:7));
 $('tabs').innerHTML=names.map((n,i)=>'<button data-tab="'+i+'" class="'+(tab===i?'on':'')+'">'+n+' &nbsp; '+fmt(sets[i].length)+'</button>').join('')+(trail.length?'<button class="back" id="back">← Previous result</button>':'');
 $('stats').innerHTML=tabs[t].map(([n,fn],i)=>'<button data-mode="'+i+'" class="'+(mode===i?'on':'')+'"><strong>'+fmt(sets[tab].filter(fn).length)+'</strong><span>'+esc(n)+'</span></button>').join('');
 const types=Array.from(new Set(sets[tab].map(r=>tab?filetype(r):get(r).kind))).sort();
 $('type').innerHTML='<option value="">All types</option>'+types.map(n=>'<option>'+esc(n)+'</option>').join('');
 $('query').placeholder=tab?'File name, SHA-256, Object UID …':'Name, UID, Path, Tag, Attribute …';
 $('channel').hidden=!!tab;
 $('channel').value=$('query').value='';
 filter(selection);
}
function filter(selection=null){
 const q=$('query').value.trim().toLowerCase(),type=$('type').value,channel=$('channel').value;
 matches=[];
 sets[tab].forEach((r,i)=>{
  if(tabs[tab][mode][1](r)&&(!type||type===(tab?filetype(r):get(r).kind))&&
     (!channel||r.changed.some(k=>k.endsWith('PvP')===(channel==='pvp')))&&
     (!q||haystacks[tab][i].includes(q)))matches.push(i);
 });
 current=matches.includes(selection)?selection:matches[0];
 page=Math.max(0,Math.floor(matches.indexOf(current)/pageSize));
 render(true);
}
function objRow(r,i){
 const d=get(r),k=r.changed[0],[a,b]=vals(r,k);
 let x=show(a),y=show(b),z=delta(r,k),title=d.kind;
 if(mode===1){x=r.a.flag??'missing';y=r.b.flag??'missing';z='Flag';title='myIsDestroyableFlag'}
 else if(mode===2 && !r.icon && !r.sprite){
  x='A';y='B';z='Δ';title='Icon preview changed';
 }else if(mode===2){
  const key=r.icon?'icon':'sprite';
  const desc=e=>e[key]==null?'missing':e[key]==='""'?'empty':'set';
  x=desc(r.a);y=desc(r.b);z='Δ';title=r.icon?'myIcon':'myIconSprite';
 }else if(mode===3){[x,y]=[r.a,r.b].map(e=>e?(e.quality??'missing'):'–');z=x===y?'same':'Δ';title='myQuality'}
 else if(!k){x=r.a?'✓':'–';y=r.b?'✓':'–';z=r.duplicate||r.uncertain?'ambiguous':!r.a?'B only':!r.b?'A only':r.moved?'Path':r.modified?'File':differentArt(r)?'Icon':'same'}
 else title=(b||a).label+(r.changed.length>1?' · '+r.changed.length+' fields':'');
 return '<button data-id="'+i+'" class="item '+(i===current?'chosen':'')+'"><span class="flex">'+icon(d)+'<span><b>'+esc(d.name)+'</b><small>'+esc(title)+'</small></span></span><span class="num muted">'+esc(x)+'</span><span class="num">'+esc(y)+'</span><span class="num">'+z+'</span></button>';
}
function fileRow(f,i){
 return '<button data-id="'+i+'" class="item filerow '+(i===current?'chosen':'')+'"><span><b>'+esc(abbr(f.path))+'</b><small>'+esc([f.a?.size,f.b?.size].map(n=>n==null?'–':fmt(n)+' B').join(' → '))+'</small></span><span class="'+(issue(f)?'warn':f.state===3?'up':'muted')+'">'+esc(data.states[f.state])+(issue(f)?' ⚠':'')+'</span></button>';
}
function render(reset){
 const start=page*pageSize,count=matches.length;
 $('status').textContent=fmt(count)+(count===1?' result':' results')+' · Page '+(page+1)+' / '+Math.max(1,Math.ceil(count/pageSize));
 $('save').disabled=!count;
 $('save').textContent='JSON · '+fmt(count)+(count===1?' result ↓':' results ↓');
 $('prev').disabled=!page;$('next').disabled=start+pageSize>=count;
 $('list').innerHTML=(tab?'<div class="item title label filerow"><span>File name</span><span>Status</span></div>':'<div class="item title label"><span>Schematic</span><span>Before</span><span>After</span><span>Delta</span></div>')+
  (matches.slice(start,start+pageSize).map(i=>(tab?fileRow:objRow)(sets[tab][i],i)).join('')||'<p class="empty">No matches in this category.</p>');
 if(reset){
  $('list').scrollTop=0;
  $('list').querySelector('.chosen')?.scrollIntoView({block:'nearest'});
  window.scrollTo(0,0);
 }
 const r=sets[tab][current];
 $('detail').innerHTML=!r?'<div class="pad">No entry selected.</div>':tab?fileDetail(r):objDetail(r);
}
const note=text=>'<div class="notice">'+esc(text)+'</div>';
function evidence(r){
 let html='';
 if(r.diff?.length)html+='<div class="code">'+r.diff.map(([i,j,s])=>'<div class="'+(i?'down':'up')+'">'+(i?'A − ':'B + ')+String(i||j).padStart(3)+'   '+esc(s)+'</div>').join('')+'</div>';
 if(r.cut||r.a?.cut||r.b?.cut)html+='<p>Preview truncated. Long lines or additional changes may be missing.</p>';
 for(const k of ['a','b']){
  const d=r[k];if(!d)continue;
  const title=k.toUpperCase()+' · '+esc(data.labels[k==='a'?0:1]);
  if(d.error)html+=note(k.toUpperCase()+' · '+d.status+' · '+d.error);
  html+='<details><summary>'+title+' · SHA-256'+(d.lines?' and source':'')+'</summary><code class="path">'+esc(d.sha||'no hash')+'</code>';
  if(d.lines)html+='<div class="code">'+d.lines.map((s,n)=>String(n+1).padStart(3)+'  '+esc(s)).join('\n')+'</div>';
  html+='</details>';
 }
 return html;
}
function fileDetail(f){
 let h='<div class="hero pad"><span class="tag">'+esc(data.states[f.state])+'</span><h2>'+esc(abbr(f.path))+'</h2><code class="path">'+esc(f.path)+'</code></div><div class="pad">';
 if(f.state>=2)h+=note('Check export coverage before drawing conclusions about added or removed content.');
 const links=objects.flatMap((r,i)=>[r.a,r.b].some(d=>d?.path===f.path)?['<button class="ref" data-object="'+i+'">View '+esc(get(r).name)+' →</button>']:[]);
 if(links.length)h+=links.join('');
 else if(!f.diff?.length)h+='<p>File metadata only. Matching, binary or large files may have no text preview.</p>';
 else h+='<p>Text differences only. Gameplay effects require review.</p>';
 return h+evidence(f)+'</div>';
}

function effectChart(r){
 if(!r.changed.length||r.duplicate)return ''
 const rows=r.changed.map(k=>{
  const [a,b]=vals(r,k),v=b||a
  const high=Math.max(Math.abs(Number(a?.raw||0)),Math.abs(Number(b?.raw||0)),1e-80)
  const bars=[a,b].map((x,i)=>{
   const w=x?Math.abs(Number(x.raw))*100/high:0
   return '<div class="effect-bar '+(i?'up':'down')+'"><b>'+(i?'B':'A')+' · '+esc(show(x))+'</b><i><em style="width:'+w+'%"></em></i><small>'+(x?'Line '+x.line:'Missing')+'</small></div>'
  }).join('')
  const rel=r.deltas[k]?.rel
  const name=v.attr==='1EAD79866AB4D86A0003DB42D79B6D55'?'Augment Efficiency':v.label
  return '<div class="effect-row"><div class="line wrap"><strong>'+esc(name)+' · '+(v.key.endsWith('PvP')?'PvP':'Base')+'</strong><span class="spacer"></span><b>'+delta(r,k)+'</b></div>'+bars+(rel?'<small>'+esc(rel)+' relative to A</small>':'')+'</div>'
 }).join('')
 return '<div class="box" id="effect-chart"><div class="label">Changed effects · '+r.changed.length+'</div>'+rows+'<small>PP = percentage points. Bars share a scale within each pair.</small></div>'
}
function objDetail(r){
 const d=get(r),first=r.changed[0],[a,b]=vals(r,first),v=b||a;
 let h='<div class="hero pad"><div class="line">'+icon(d)+'<div><div class="label">'+esc(d.kind)+' &nbsp; / &nbsp; PrototypeLayout</div><h2>'+esc(d.name)+'</h2></div></div>';
 h+=iconPair(r);
 if(v){
  h+=effectChart(r)
 }else h+='<p>'+(!r.a||!r.b?'No unique match.':r.uncertain?'Match unresolved.':'No changes in the effect values checked.')+'</p>';
 h+='</div><div class="pad">';
 if(r.a&&r.b&&r.a.name!==r.b.name)h+='<p>'+esc(r.a.name)+' → '+esc(r.b.name)+'</p>';
 if(r.duplicate)h+=note('Duplicate object UID. Each candidate is listed separately.');
 if(r.unreadable)h+=note('Unable to parse the other version. See the file entry for details.');
 else if(r.uncertain)h+=note('Replacement value order or ID is ambiguous. .rejuice omits these differences.');
 else if(r.position)h+='<p>Replacement values are matched by entry ID. Order may affect the result.</p>';
 if(r.missing)h+=note('No explicit quality in '+[r.a&&r.a.quality==null?'A':'',r.b&&r.b.quality==null?'B':''].filter(Boolean).join(' and ')+'. Inheritance and loot filters have not been verified.');
 if(r.icon||r.sprite)h+=note([r.icon?'myIcon':'',r.sprite?'myIconSprite':''].filter(Boolean).join(' and ')+' changed.');
 else if(differentArt(r))h+=note('The icon previews differ even though the icon references match.');
 if(keys(r).length)h+='<h3>Effect values</h3><table><tr><th>Attribute</th><th>A</th><th>B</th><th>Delta</th></tr>'+keys(r).map(k=>{
  const [x,y]=vals(r,k),f=y||x;
  return '<tr><td>'+esc(f.label)+'<small>'+esc(f.key)+(f.key.endsWith('PvP')?' · PvP':' · Base')+'</small></td><td>'+esc(show(x))+'</td><td>'+esc(show(y))+'</td><td>'+delta(r,k)+'</td></tr>';
 }).join('')+'</table><small>PP = percentage points · A dash indicates a missing value.</small>';
 h+='<h3 style="margin-top:14px">Source evidence</h3>';
 for(const path of new Set([r.a?.path,r.b?.path].filter(Boolean))){
  const target=data.files.findIndex(f=>f.path===path);
  h+='<code class="path">'+esc(path)+'</code>';
  if(target>=0)h+='<button class="sm" data-file="'+target+'">Open file entry →</button>';
 }
 h+=evidence(r);
 h+='<details><summary>Object UID and tags</summary><code class="path">'+r.uid+'</code>'+[r.a,r.b].map((e,i)=>e?'<b>'+esc(data.labels[i])+'</b><code class="path">'+esc(e.tags.join(' · '))+'</code>':'').join('')+'</details>';
 const attrs=new Map();
 for(const side of ['a','b'])for(const f of Object.values(r[side]?.values||{}))if(f.attr)attrs.set(f.attr,f.label);
 if(attrs.size)h+='<h3 style="margin-top:15px">Matching attribute UID</h3>';
 for(const [id,title] of attrs){
  h+='<p>'+esc(title)+'</p><code class="path">'+id+'</code>';
  const links=[];
  objects.forEach((e,i)=>{
   if(i===current)return;
   const sides=['a','b'].filter(s=>Object.values(e[s]?.values||{}).some(f=>f.attr===id));
   if(sides.length)links.push('<button class="ref" data-object="'+i+'">'+esc(get(e).name)+' · '+sides.join('/').toUpperCase()+' →</button>');
  });
  h+=links.join('')||'<small>No other matches in this selection.</small>';
 }
 return h+'</div>';
}
$('query').oninput=$('type').onchange=$('channel').onchange=()=>filter();
$('tabs').onclick=e=>{
 if(e.target.id==='back'){
  const last=trail.pop();
  setTab(last.tab,last.mode);
  $('query').value=last.q;$('type').value=last.type;$('channel').value=last.channel;
  filter(last.current);$('list').scrollTop=last.top;
  window.scrollTo(0,last.y);
  return;
 }
 const b=e.target.closest('[data-tab]');
 if(b){trail.length=0;setTab(+b.dataset.tab)}
};
$('stats').onclick=e=>{const b=e.target.closest('[data-mode]');if(b)setTab(tab,+b.dataset.mode)};
$('list').onclick=e=>{const b=e.target.closest('[data-id]');if(b){current=+b.dataset.id;render(false)}};
$('detail').onclick=e=>{
 const b=e.target.closest('button');
 if(!b)return;
 trail.push({tab,mode,current,q:$('query').value,type:$('type').value,channel:$('channel').value,top:$('list').scrollTop,y:window.scrollY});
 if(trail.length>80)trail.shift();
 if(b.hasAttribute('data-file'))setTab(1,6,+b.dataset.file);
 if(b.hasAttribute('data-object'))setTab(0,7,+b.dataset.object);
};
function turn(n){page+=n;current=matches[page*pageSize];render(true)}
$('prev').onclick=()=>turn(-1);$('next').onclick=()=>turn(1);
$('save').onclick=()=>{
 const link=document.createElement('a');
 const findings=matches.map(i=>{
  const row=sets[tab][i];
  return !tab&&differentArt(row)?{...row,iconPreviewChanged:true}:row;
 });
 const report={scope:names[tab],labels:data.labels,created:data.created,parser:data.parser,profile:data.profile,
  mode:tabs[tab][mode][0],search:$('query').value,type:$('type').value,channel:$('channel').value,findings};
 link.href=URL.createObjectURL(new Blob([JSON.stringify(report,(k,v)=>k==='lines'||k==='art'?undefined:v,2)],{type:'application/json'}));
 link.download='Rejuice-private-'+names[tab]+'-'+matches.length+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),4000);
};
setTab(objects.length?0:1);
