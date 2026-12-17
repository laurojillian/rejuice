// Verify saved reports in a fresh offline browser after the original folders move.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const {execFileSync} = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const {pathToFileURL} = require('node:url')

const fixture = [
  'from test_local_icons import *',
  'import sys',
  'home = Path(sys.argv[1])',
  'roots = make_pair(home)',
  'report = extract(home, roots)',
  'report.replace(home/"Schematics.html")',
  'folder = engine.run(roots, ["Alpha","Beta"], "Game Files", data=home/"Data")["directory"]',
  'insights.build(folder)',
  'stop = Event()',
  'with closing(insights.open_cache(folder)) as db, lookup.connection(folder/"Index.sqlite3", stop) as raw:',
  '    studio.write(home, db, raw, stop)',
  'for root in roots: root.parent.rename(root.parent.with_suffix(".offline"))'
].join('\n')

async function test(){
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'rejuice-icons-'))
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try{
    execFileSync('python',['-B','-c',fixture,home])
    const page=await browser.newPage({offline:true,viewport:{width:1440,height:960}})
    page.setDefaultTimeout(10000)
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message))
    page.on('request',req=>{
      if(/^https?:/.test(req.url()) || (req.url().startsWith('file:') && !req.isNavigationRequest()))
        errors.push(req.url())
    })
    const open=name=>page.goto(pathToFileURL(path.join(home,name+'.html')).href)
    await open('Schematics')
    await page.locator('.art-pair').waitFor()
    const pair=await page.locator('.art-pair img').evaluateAll(async images=>Promise.all(images.map(async img=>{
      await img.decode()
      return [img.naturalWidth,img.src]
    })))
    assert.equal(pair.length,2)
    assert.equal(pair[0][0],16)
    assert.notEqual(pair[0][1],pair[1][1])
    assert.equal(await page.locator('#list .item .ico').first().getAttribute('src'),pair[1][1])
    await page.click('[data-mode="2"]')
    assert.equal(await page.locator('#list button.item').count(),2)
    assert.match(await page.locator('#list').innerText(),/Icon preview changed/i)
    assert.equal(await page.locator('.art-pair img').count(),2)
    const [metadataDownload]=await Promise.all([page.waitForEvent('download'),page.click('#save')])
    const json=JSON.parse(fs.readFileSync(await metadataDownload.path(),'utf8'))
    assert.ok(json.findings.every(row=>row.iconPreviewChanged && !row.a.art && !row.b.art))
    assert.ok(!JSON.stringify(json).includes('data:image/'))
    await open('Export-Studio')
    await page.waitForSelector('body[data-ready]')
    await page.selectOption('#scope','catalog')
    await page.fill('#q','Demo 2')
    await page.press('#q','Enter')
    const entry=page.locator('#list .result button').first()
    await entry.click()
    assert.equal(await entry.locator('img').getAttribute('src'),pair[1][1])
    assert.equal(await page.evaluate(async()=>{
      await preview()
      const key=cards[0].list[0].e.icon
      return (await loads.get(key)).icon.width
    }),12)
    const ready=page.waitForEvent('download')
    await page.click('#single')
    const file=await (await ready).path()
    const png=fs.readFileSync(file)
    assert.deepEqual([png.readUInt32BE(16),png.readUInt32BE(20)],[1600,900])
    assert.deepEqual(errors,[])
    console.log('Offline A/B sprite comparison, unchanged Studio thumbnail and PNG passed')
  }finally{
    await browser.close()
    fs.rmSync(home,{recursive:true,force:true})
  }
}
test().catch(error=>{console.error(error);process.exitCode=1})
