'use strict'
// All writers are local. ZIP members use UTF-8 names and stored bytes (PNG is already compressed).
const utf8=new TextEncoder()
const crcTable=Uint32Array.from({length:256},(_,n)=>{
 let v=n;for(let i=0;i<8;i++)v=(v&1)?0xedb88320^(v>>>1):v>>>1
 return v>>>0
})
function crc32(bytes){
 let n=0xffffffff
 for(let i=0;i<bytes.length;i++)n=crcTable[(n^bytes[i])&255]^(n>>>8)
 return (n^0xffffffff)>>>0
}
function pack(parts){
 const buf=new ArrayBuffer(parts.reduce((a,[n])=>a+n,0)),d=new DataView(buf)
 let i=0
 for(const [w,n] of parts){w===2?d.setUint16(i,n,true):d.setUint32(i,n,true);i+=w}
 return buf
}
class Archive{
 constructor(){this.parts=[];this.index=[];this.offset=0;this.length=0;this.count=0}
 add(path,data){
  const name=utf8.encode(path),bytes=typeof data==='string'?utf8.encode(data):data
  if(name.length>65535||this.offset+bytes.length>0xff000000||this.count>=65534)throw Error('ZIP size limit reached. Select fewer records.')
  const common=[[2,20],[2,2048],[2,0],[2,0],[2,33],[4,crc32(bytes)],[4,bytes.length],[4,bytes.length],[2,name.length],[2,0]]
  const header=pack([[4,0x04034b50],...common])
  const dir=pack([[4,0x02014b50],[2,20],...common,[2,0],[2,0],[2,0],[4,0],[4,this.offset]])
  this.parts.push(header,name,bytes);this.index.push(dir,name)
  this.length+=dir.byteLength+name.length;this.offset+=header.byteLength+name.length+bytes.length;this.count++
 }
 finish(type='application/zip'){
  const end=pack([[4,0x06054b50],[2,0],[2,0],[2,this.count],[2,this.count],[4,this.length],[4,this.offset],[2,0]])
  return new Blob([...this.parts,...this.index,end],{type})
 }
}
const esc=s=>String(s??'').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&apos;')
const safe=s=>String(s??'').replace(/[\r\n\t]+/g,' ').replace(/\s+/g,' ').trim()
const slug=s=>safe(s).replace(/[^\p{L}\d.-]+/gu,'-').replace(/^[.-]+|[.-]+$/g,'').slice(0,72)||'Selection'
function csv(table){
 const cell=x=>{
  let value=String(x??'')
  if(typeof x!=='number'&&/^[\s\uFEFF]*[=+@\-]/.test(value))value="'"+value
  return '"'+value.replaceAll('"','""')+'"'
 }
 return '\ufeff'+table.map(row=>row.map(cell).join(',')).join('\r\n')
}
function workbook(table){
 const z=new Archive(),base='http://schemas.openxmlformats.org',ss=base+'/spreadsheetml/2006/main',rel=base+'/officeDocument/2006/relationships'
 const xml='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
 const relationships=links=>xml+'<Relationships xmlns="'+base+'/package/2006/relationships">'+links.map(([kind,path],i)=>'<Relationship Id="rId'+(i+1)+'" Type="'+rel+'/'+kind+'" Target="'+path+'"/>').join('')+'</Relationships>'
 z.add('[Content_Types].xml',xml+'<Types xmlns="'+base+'/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+[['workbook.xml','sheet.main'],['worksheets/sheet1.xml','worksheet'],['styles.xml','styles']].map(([p,t])=>'<Override PartName="/xl/'+p+'" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.'+t+'+xml"/>').join('')+'</Types>')
 z.add('_rels/.rels',relationships([['officeDocument','xl/workbook.xml']]))
 z.add('xl/workbook.xml',xml+'<workbook xmlns="'+ss+'" xmlns:r="'+rel+'"><sheets><sheet name=".rejuice changes" sheetId="1" r:id="rId1"/></sheets></workbook>')
 z.add('xl/_rels/workbook.xml.rels',relationships([['worksheet','worksheets/sheet1.xml'],['styles','styles.xml']]))
 z.add('xl/styles.xml',xml+'<styleSheet xmlns="'+ss+'"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FF6DE8CC"/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF14293C"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf xfId="0" fontId="0" fillId="0" borderId="0" numFmtId="0"/><xf xfId="0" fontId="1" fillId="2" borderId="0" numFmtId="0" applyFont="1" applyFill="1"/><xf xfId="0" fontId="0" fillId="0" borderId="0" numFmtId="0" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
 const col=i=>String.fromCharCode(65+i)
 const body=table.map((row,i)=>'<row r="'+(i+1)+'" ht="'+(i?48:26)+'" customHeight="1">'+row.map((v,j)=>{
  const addr=col(j)+(i+1)
  if(typeof v==='number'&&Number.isFinite(v))return '<c r="'+addr+'"><v>'+v+'</v></c>'
  if(String(v??'').length>32767)throw Error('Cell exceeds the Excel text limit. Choose JSON for this selection.')
  return '<c r="'+addr+'" t="inlineStr" s="'+(i?2:1)+'"><is><t xml:space="preserve">'+esc(v)+'</t></is></c>'
 }).join('')+'</row>').join('')
 const cols=table[0].map((h,i)=>'<col min="'+(i+1)+'" max="'+(i+1)+'" width="'+([34,19,21,24,30,30,17,20,20,16,15,20,27,54,39][i]||25)+'" customWidth="1"/>').join('')
 z.add('xl/worksheets/sheet1.xml',xml+'<worksheet xmlns="'+ss+'"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>'+cols+'</cols><sheetData>'+body+'</sheetData><autoFilter ref="A1:'+col(table[0].length-1)+table.length+'"/></worksheet>')
 return z.finish('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
}
function parseCSV(input){
 const doc=input.replace(/^\ufeff/,'').replace(/\r\n?/g,'\n')
 const header=doc.split('\n')[0]
 const sep=header.includes(';')&&!header.includes(',')?';':','
 const rows=[];let line=[],field='',q=false
 for(let i=0;i<=doc.length;i++){
  const ch=doc[i]??'\n'
  if(ch==='"'&&q&&doc[i+1]==='"'){field+='"';i++}
  else if(ch==='"')q=!q
  else if(!q&&(ch===sep||ch==='\n')){
   line.push(field.trim());field=''
   if(ch==='\n'){if(line.some(Boolean))rows.push(line);line=[]}
  }else field+=ch
 }
 if(q||!rows.length)throw Error('Invalid or empty CSV.')
 const keys=rows.shift().map(x=>x.toLowerCase())
 if(new Set(keys).size!==keys.length)throw Error('Duplicate CSV columns.')
 return rows.map((row,i)=>{
  if(row.length!==keys.length)throw Error('Invalid CSV column count on row '+(i+2)+'.')
  return Object.fromEntries(keys.map((k,j)=>[k,row[j]]))
 })
}
function wikiRows(input){
 const clean=input.replace(/^\ufeff/,'').trim()
 const doc=/^[\[{]/.test(clean)?JSON.parse(clean):parseCSV(clean)
 const list=Array.isArray(doc)?doc:doc.items??doc.entries
 if(!Array.isArray(list)||!list.length||list.length>50000)throw Error('Provide 1–50,000 rows as CSV or a JSON array.')
 return list.map((row,i)=>{
  if(!row||typeof row!=='object'||Array.isArray(row))throw Error('Invalid row '+(i+1))
  const o=Object.fromEntries(Object.entries(row).map(([k,v])=>[k.trim().toLowerCase(),v]))
  const out={name:safe(o.name??o.item),uid:safe(o.uid??o.key),field:safe(o.field??o.stat),mode:safe(o.mode),value:safe(o.value??o.b??o.after),unit:safe(o.unit)}
  if(!out.name&&!out.uid)throw Error('Missing name or UID at row '+(i+1))
  return out
 })
}
if(typeof module!=='undefined')module.exports={Archive,workbook,csv,parseCSV,wikiRows}
