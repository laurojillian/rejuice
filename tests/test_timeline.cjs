// Playwright and desktop Chrome. Synthetic fixtures are created in a temporary directory.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const {execFileSync}=require('node:child_process'),{pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 const base=fs.mkdtempSync(path.join(os.tmpdir(),'rejuice-timeline-'))
 try{
  const script="import test_versions,timeline,vault,sys;from pathlib import Path;data,_,_=test_versions.fixture(Path(sys.argv[1]))\nwith vault.connect(data) as db:timeline.rule(db,'Tag','Check_Tag');timeline.rule(db,'Exact file','before.bin')\ntimeline.write(data)"
  execFileSync('python',['-B','-X','utf8','-c',script,base],{cwd:__dirname})
  {
   const file=path.resolve(base,'Data','Version-History.html')
   const p=await browser.newPage({offline:true,viewport:{width:1440,height:1000}})
   const errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(/^https?:/.test(req.url()))errors.push(req.url())})
   await p.goto(pathToFileURL(file).href)
   await p.waitForSelector('body[data-ready]')
   p.setDefaultTimeout(4500)
   const tab=x=>p.locator('#tabs button').filter({hasText:x}).click()
   const has=t=>p.locator('#detail').getByText(t).first().waitFor()
   const fit=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   {
    await has('Demo')
    await has('Earlier content restored')
    await has('Returned to a previous value')
    await tab('File watches');await has('File history · B only');await has('SHA-256 ·')
    await tab('Returns')
    assert.equal(await p.locator('#list button').count(),2)
    await tab('Watchlist');await has('Demo')
    await p.selectOption('#a','0');await p.selectOption('#b','2')
    await has('Unchanged')
    await tab('Review');await has('Placeholder');await has('Returned after gap')
    await tab('Moved files');await has('Identical file content')
   }
   await p.setViewportSize({width:390,height:870});await fit()
   await tab('Changes');await fit()
   assert.deepEqual(errors,[])
   console.log('Three simulated snapshots passed',await p.innerText('#tabs'))
   await p.close()
  }
 }finally{
  await browser.close()
  fs.rmSync(base,{recursive:true,force:true})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
