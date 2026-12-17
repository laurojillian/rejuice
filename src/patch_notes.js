/* Conservative local matching. A mention, a missing field or a relative delta is not a match. */
'use strict'
const PatchNotes=(()=>{
 const clean=s=>String(s??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase()
   .replace(/[’']/g,'').replace(/[^a-z0-9]+/g,' ').trim()
 const aliases={
  rate:['damage per stack','weapon damage per stack','weapon damage bonus per stack'],
  cap:['maximum stacks','max stacks','stack limit'],hits:['stacks required','hits required'],
  duration:['duration'],radius:['radius','disorientation radius'],transfer:['damage transfer','transferred damage'],
  transferTotal:['damage with backpack'],transferBase:['damage without backpack'],
  radiusTotal:['disorient radius with backpack'],radiusBase:['disorient radius without backpack'],
  crit:['crit damage','chd'],magazine:['magazine bonus']
 }
 const normUnit=u=>({seconds:'s',second:'s',sec:'s',meters:'m',metres:'m',meter:'m',metre:'m',percent:'%'})[u]??u
 function parseValue(s){
  const m=String(s??'').trim().match(/^([+-]?\d+(?:[.,]\d+)?)\s*(%|percent|m|meters?|metres?|s|sec|seconds?)?$/i)
  if(!m)return null
  const n=Number(m[1].replace(',','.'))
  return Number.isFinite(n)&&Math.abs(n)<1e12?{n,u:normUnit((m[2]||'').toLowerCase())}:null
 }
 function parse(text){
  if(text.length>500000)throw Error('Use a smaller file (up to 500,000 characters).')
  const trimmed=text.replace(/^\uFEFF/,'').trim()
  if(!trimmed)throw Error('Paste a note or select a local file.')
  if(/^(?:\[\s*[{\]]|\{)/.test(trimmed)){
   const list=JSON.parse(trimmed)
   if(!Array.isArray(list))throw Error('JSON must be an array of notes.')
   return list.map((v,i)=>{
    if(!v||typeof v!=='object'||Array.isArray(v)||typeof v.name!=='string')throw Error('Each JSON note needs a name.')
    return {name:v.name,field:v.field,from:v.from,to:v.to,mode:v.mode,category:v.category,raw:JSON.stringify(v),line:i+1}
   })
  }
  const lines=[]
  for(const [index,raw] of text.split(/\r?\n/).entries()){
   const t=raw.replace(/^\s*(?:[-*•#>]+\s*)+/,'').replace(/[*\x60]/g,'').trim()
   if(!t)continue
   const parts=t.split('|').map(s=>s.trim())
   if(parts.length===4||parts.length===5){
    const [name,field,from,to,mode]=parts
    lines.push({name,field,from,to,mode,raw,line:index+1})
   }else lines.push({raw,t,line:index+1})
  }
  return lines
 }
 function audit(text,entries){
  const input=parse(text)
  if(!input.length||input.length>2000)throw Error('Use 1 to 2,000 non-empty lines.')
  const names=new Map()
  for(const e of entries){
   for(const name of new Set([clean(e.name),clean(e.alias)])){
    if(!name)continue
    if(!names.has(name))names.set(name,[])
    names.get(name).push(e)
   }
  }
  const links=new Map(),notes=[]
  let heading=null
  for(const line of input){
   const {raw}=line
   function result(status,reason,entry=null,field=null){
    const r={line:line.line,raw,status,reason,key:entry?.key||'',name:entry?.name||'',field:field?.label||'',mode:field?.mode||''}
    notes.push(r)
    if(entry){
     if(!links.has(entry.key))links.set(entry.key,[])
     links.get(entry.key).push(r)
    }
   }
   if(raw.length>1500){result('Unverified','Split this line into individual claims.');heading=null;continue}
   let claim=line,candidates=[]
   if(line.t!=null){
    const isHeading=/^\s*#/.test(raw)
    let t=line.t,found=false
    const add=t.match(/^new\s+(named item|exotic|gear set|brand set|blueprint|schematic|bounty|npc|cosmetic|talent)\s*[:–-]\s*(.+)$/i)
    if(add){
     heading=null
     candidates=(names.get(clean(add[2]))||[]).filter(e=>clean(e.category)===clean(add[1]))
     if(candidates.length!==1)result('Unverified','No unique definition in this report.')
     else if(candidates[0].status==='B only')result('Confirmed','Present only in B. Release availability is unverified.',candidates[0])
     else result('Unverified','This definition is not unique to B.',candidates[0])
     continue
    }
    const parts=[...t.matchAll(/\S+/g)].slice(0,20)
    for(let i=parts.length-1;i>=0;i--){
     const end=parts[i].index+parts[i][0].length
     const key=clean(t.slice(0,end))
     if(!names.has(key))continue
     candidates=names.get(key)
     t=t.slice(end).replace(/^[\s:–—-]+/,'')
     found=true;heading=null;break
    }
    if(found&&!t&&candidates.length===1){heading=candidates[0];result('Mentioned','Name only. Check the field claims below.',heading);continue}
    if(isHeading&&!found)heading=null
    if(!found&&heading)candidates=[heading]
    const modes=[...t.matchAll(/\b(PvP|PvE|Base)\b/gi)]
    if(modes.length>1){result('Unverified','Use one mode per line.',candidates.length===1?candidates[0]:null);continue}
    t=t.replace(/[([]?\b(PvP|PvE|Base)\b[)\]]?/gi,' ').replace(/[.:]\s*$/,'').trim()
    const pair=t.match(/^(.+?)\s*(?:[:–—-]\s*)?(?:(increased|decreased|changed|reduced|raised|lowered)\s+)?(?:from\s+)?([+-]?\d+(?:[.,]\d+)?\s*(?:%|percent|m|meters?|metres?|s|sec|seconds?)?)\s*(?:→|->|\bto\b)\s*(.+)$/i)
    const single=t.match(/^(.+?)\s*(?::|=|\bto\b)\s*([+-]?\d+(?:[.,]\d+)?\s*(?:%|percent|m|meters?|metres?|s|sec|seconds?)?)$/i)
    if(pair)claim={field:pair[1],verb:pair[2],from:pair[3],to:pair[4],mode:modes[0]?.[1]}
    else if(single)claim={field:single[1],to:single[2],mode:modes[0]?.[1]}
    else{
     if(!found&&!/^\s*[-*•]/.test(raw))heading=null
     result('Unverified','Use one absolute before/after pair or a final value per field.',found&&candidates.length===1?candidates[0]:null)
     continue
    }
   }else{
    heading=null
    candidates=names.get(clean(line.name))||[]
    if(line.category)candidates=candidates.filter(e=>clean(e.category)===clean(line.category))
   }
   if(candidates.length!==1){result('Unverified',candidates.length?'Ambiguous name. Specify the category in JSON.':'No unique matching name in this comparison.');continue}
   const e=candidates[0]
   const mode=clean(claim.mode||'Base')
   const actualMode=mode==='pvp'?'PvP':['pve','base'].includes(mode)?'Base':''
   const matches=e.fields.filter(f=>f.mode===actualMode&&[f.label,...(aliases[f.kind]||[])].some(label=>clean(label)===clean(claim.field)))
   if(matches.length!==1){result('Unverified','No unique field for this mode. Check the field label.',e);continue}
   const f=matches[0]
   const before=claim.from!=null&&claim.from!==''
   const a=before?parseValue(claim.from):null,b=parseValue(claim.to)
   if(!b||!before&&/^\s*\+/.test(String(claim.to))||before&&!a||f.b===null||before&&f.a===null||b.u!==f.unit||before&&a.u!==f.unit){
    result('Unverified','Check the units and whether both values exist.',e,f);continue
   }
   if(claim.verb&&(/^(increased|raised)$/i.test(claim.verb)&&a.n>=b.n||/^(reduced|decreased|lowered)$/i.test(claim.verb)&&a.n<=b.n)){
    result('Unverified','The direction contradicts the supplied values.',e,f);continue
   }
   const ok=b.n===Number(f.b)&&(!before||a.n===Number(f.a))
   const fmt=v=>v==null?'—':v+f.unit
   result(ok?'Confirmed':'Different',f.mode+' · '+f.label+' · Files '+fmt(f.a)+' → '+fmt(f.b)+(before?'':' · B checked only'),e,f)
  }
  return {notes,links}
 }
 return {audit,clean}
})()
if(typeof module!=='undefined')module.exports=PatchNotes
