// Run with Node, Playwright, Chrome and the local Python installation.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const {execFileSync}=require('node:child_process'),{pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const {csv,parseCSV,wikiRows}=require('../src/studio_files.js')
assert.equal(parseCSV(csv([['Title','Name'],['=A1','Test, "name"']]))[0].title,"'=A1")
assert.equal(wikiRows('name;value\nTest;17')[0].value,'17')
assert.throws(()=>wikiRows('name,value\nA,"unclosed'))
assert.throws(()=>wikiRows('[{}]'))
assert.equal(wikiRows('{"items":[{"name":"Sample","value":0}]}')[0].value,'0')
const py=(code,args=[])=>execFileSync('python',['-B','-X','utf8','-c',code,...args],{cwd:__dirname,encoding:'utf8'})
async function run(){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'rejuice-studio-'))
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  const synthetic=py("import test_versions,sys,insights,lookup,studio,threading;from pathlib import Path;data,_,runs=test_versions.fixture(Path(sys.argv[1]));d=insights.open_cache(runs[0]);stop=threading.Event()\nwith lookup.connection(runs[0]/'Index.sqlite3',stop) as raw:print(studio.write(runs[0],d,raw,stop))\nd.close()",[tmp]).trim()
  {
   const file=synthetic
   const p=await browser.newPage({offline:true,viewport:{width:1540,height:1010},acceptDownloads:true})
   p.setDefaultTimeout(7500)
   const errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(/^https?:/.test(req.url()))errors.push(req.url())})
   await p.goto(pathToFileURL(file).href)
   await p.waitForSelector('body[data-ready]',{timeout:25000})
   // The sprite is deliberately off-center, both on black and with true alpha.
   const masks=await p.evaluate(async()=>{
    const source=document.createElement('canvas')
    source.width=52;source.height=44
    const g=source.getContext('2d'),out=[]
    for(const bg of ['black','transparent']){
     g.clearRect(0,0,52,44);g.fillStyle=bg;g.fillRect(0,0,52,44)
     g.fillStyle='red';g.fillRect(16,3,28,12)
     const {icon}=cardArt(await image(source.toDataURL()))
     out.push([icon.width,icon.height,...icon.getContext('2d').getImageData(1,1,1,1).data])
    }
    return out
   })
   for(const mask of masks)assert.deepEqual(mask,[28,12,255,255,255,255])
   const click=id=>p.locator('#'+id).click()
   const filter=async q=>{await p.fill('#q',q);await p.press('#q','Enter')}
   const matches=()=>p.evaluate(()=>matchList.map(e=>e.name))
   const pick=async n=>{await filter(n);await p.locator('#list .result button').first().click();await p.evaluate(()=>preview())}
   const multi=async names=>{
    await click('clear')
    for(const n of names){await filter(n);await p.locator('#list .result input').first().check()}
    await p.evaluate(()=>preview())
   }
   const download=async(id='save',timeout=15000)=>{
    const wait=p.waitForEvent('download',{timeout})
    await click(id)
    const result=await wait
    const name=path.join(tmp,result.suggestedFilename())
    await result.saveAs(name)
    return name
   }
   const save=async fmt=>{await p.selectOption('#format',fmt);return download()}
   const fits=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   await pick('Demo')
   if(process.argv.includes('--shots'))await p.screenshot({path:'screenshots/Export-Studio.png'})
   const png=await save('png')
   const dims=f=>[fs.readFileSync(f).readUInt32BE(16),fs.readFileSync(f).readUInt32BE(20)]
   assert.deepEqual(dims(png),[1600,900])
   await p.selectOption('#resolution','3840')
   assert.deepEqual(dims(await download('single')),[3840,2160])
   await p.selectOption('#resolution','custom');await p.selectOption('#ratio','4:5');await p.fill('#width','1200')
   await click('branding');await p.fill('#watermark','My local test')
   await p.setInputFiles('#logoFile',png)
   await p.waitForFunction(()=>personal!==null)
   assert.deepEqual(dims(await download('single')),[1200,1500])
   await click('removeLogo');await p.fill('#watermark','');await click('branding')
   await p.selectOption('#resolution','1600')
   const names=['Demo','Placeholder']
   await multi(names)
   const zip=await save('png')
   assert.equal(Number(py("from zipfile import ZipFile;import sys;z=ZipFile(sys.argv[1]);assert z.testzip() is None;print(len(z.namelist()))",[zip])),names.length)
   await click('roundup')
   assert.equal(await p.evaluate(()=>cards.length),1)
   const summary=await download('single')

   await p.selectOption('#resolution','1080')
   const portrait=await download('single')
   assert.deepEqual(dims(portrait),[1080,1350])
   await p.selectOption('#resolution','1600')
   await click('detail')
   for(const format of ['json','csv','xlsx','md','html','discord','reddit']){
    const out=await save(format)
    assert(fs.statSync(out).size>50)
    if(format==='json')assert.equal(JSON.parse(fs.readFileSync(out,'utf8')).entries.length,names.length)
    if(format==='xlsx'){
     py("import sys,zipfile,xml.etree.ElementTree as ET;z=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None;[ET.fromstring(z.read(k)) for k in z.namelist()]",[out])
    }
    if(['md','html','reddit'].includes(format))assert(fs.readFileSync(out,'utf8').includes(names[0]))
   }
   await click('textTab')
   assert((await p.inputValue('#community')).includes(names[0]))
   await p.selectOption('#platform','reddit')
   await p.fill('#community','Edited text');await click('regenerate')
   assert((await p.inputValue('#community')).includes('The Division 2'))
   await click('wikiTab')
   const input='name\nDemo'
   await p.setInputFiles('#wikiFile',{name:'example.csv',mimeType:'text/csv',buffer:Buffer.from(input)})
   await p.waitForSelector('#handoff:enabled')
   await click('checkSelection')
   const handoff=await download('handoff')
   py("from zipfile import ZipFile;import json,sys;z=ZipFile(sys.argv[1]);assert z.testzip() is None and 'Claude.md' in z.namelist();assert json.loads(z.read('Evidence.json'))['results']",[handoff])
   await p.setInputFiles('#wikiFile',{name:'test.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify([{name:names[0]}]))})
   await p.waitForFunction(()=>document.getElementById('wikiState').innerText.includes('Present'))
   await p.setViewportSize({width:390,height:844});await fits()
   await click('designTab');await fits()
   assert.deepEqual(errors,[])
   console.log('Synthetic offline studio passed')
   await p.close()
  }
 }finally{
  await browser.close()
  if(path.dirname(path.resolve(tmp))===path.resolve(os.tmpdir())&&path.basename(tmp).startsWith('rejuice-studio-'))fs.rmSync(tmp,{recursive:true,force:true})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
