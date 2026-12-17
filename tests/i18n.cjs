// Browser acceptance with simulated data. Use an empty directory outside the source tree.
const {chromium}=require('playwright')
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs')
const dir=path.resolve(process.argv[2]),base=process.env.STUDIO_URL||'http://127.0.0.1:8765/'
const file=n=>path.join(dir,n)
const old=process.env.OLD_STUDIO_URL
async function check(browser,locale){
 const p=await browser.newPage({viewport:{width:1440,height:928},locale})
 const errors=[],posts=[]
 p.on('pageerror',e=>{console.error(e);errors.push(e.message)})
 p.on('request',r=>{if(r.method()==='POST')posts.push(new URL(r.url()).pathname)})
 p.on('response',r=>{if(!r.ok())console.log(r.status(),r.url().split('?')[0])})
 p.setDefaultTimeout(6500)
 const $=s=>p.locator(s).first(),click=k=>$('[data-do="'+k+'"]').click()
 const style=k=>$('[data-style="'+k+'"]'),art=id=>$('[data-object="'+id+'"]'),hit=id=>$('[data-oid="'+id+'"]')
 const lang=()=>p.locator('html').getAttribute('lang')
 const save=async(btn,n)=>{
  const promise=p.waitForEvent('download',{timeout:16000})
  await click(btn);await (await promise).saveAs(file(n))
 }
 const project=async n=>{await save('save',n);return JSON.parse(fs.readFileSync(file(n)))}
 const shot=async n=>{
  await $('#toast').waitFor({state:'hidden',timeout:9000})
  await p.mouse.move(2,2)
  await p.screenshot({path:file(n+'.png')})
 }
 const load=async n=>{
  await $('#project').setInputFiles(file(n))
  await p.waitForTimeout(180)
  if(await $('[data-do=ok]').isVisible())await click('ok')
  await p.waitForFunction(()=>!document.querySelector('main').inert)
 }
 const checkView=async(label)=>{
  const issues=await p.evaluate(()=>{
   const root=document.querySelector('dialog[open]')||document
   const bad=[...root.querySelectorAll('header, nav, .sheetbar, #props,.work,.matchBox, #dialog,button, .objectPanel h3, footer')].filter(el=>
    el.clientWidth&&el.scrollWidth>el.clientWidth+3).map(el=>[el.id||el.className||el.innerText.slice(0,15),el.scrollWidth-el.clientWidth])
   return bad
  })
  if(issues.length)console.log(locale,label,issues)
  if(locale==='en-US'){
   const text=await p.evaluate(()=>[...document.querySelectorAll('body *:not(svg *)')].filter(e=>e.offsetWidth&&!e.closest('#language,#art')).flatMap(e=>[e.title,e.placeholder,...[...e.childNodes].filter(c=>c.nodeType===3).map(c=>c.textContent)]).join(' '))
   assert(!/[一-龥]|undefined/.test(text),text)
  }
 }
 if(old&&locale==='en-US'){
   await p.goto(old);await $('#art text').waitFor()
   assert.equal((await project('prior.json')).studio_version,'0.1.3')
 }
 await p.goto(base);await hit('unit:M').waitFor()
 assert.equal(await lang(),locale)
 assert.equal(await hit('simulation').count(),0)
 for(const width of [1152,1280,1440,1920]){
  await p.setViewportSize({width,height:width===1152?720:928})
  await checkView('toolbar '+width)
 }
 await p.setViewportSize({width:1440,height:928})
 await shot(locale+'-editor')
 if(locale==='en-US'){
  await $('#language').selectOption('zh-CN')
  await shot('switched')
  await $('#language').selectOption(locale)
 }
 await hit('label:M').click();await $('#markerPreset').selectOption('0');await click('assistant');await $('#stripImage[href]').waitFor()
 await checkView('assistant')
 await shot(locale+'-marker')
 await click('close')
 await click('straighten');await $('#turn').waitFor();await checkView('straighten');await click('close')
 await click('library');await checkView('library');await click('close')
 await click('presets');await checkView('presets');await click('close')
 await click('help');await checkView('help');await click('close')
 await click('table')
 const cell=r=>$('#sheet td[data-r="'+r+'"][data-c="3"]')
 const center=async a=>{let b=await a.boundingBox();return [b.x+b.width/2,b.y+b.height/2]}
 await p.mouse.move(...await center(cell(1)));await p.mouse.down();await p.mouse.move(...await center(cell(3)),{steps:8});await p.mouse.up()
 await checkView('table');await shot(locale+'-sheet')
 const selected=()=>p.locator('#sheet td.chosen[data-c]').evaluateAll(c=>c.map(e=>[e.dataset.r,e.dataset.c]))
 const cells=await selected()
 assert.equal(cells.length,3)
 await $('#language').selectOption(locale==='en-US'?'zh-CN':'en-US')
 assert.deepEqual(await selected(),cells)
 await $('#language').selectOption(locale)
 await $('#closeDock').click()
 if(old&&locale==='en-US'){
  await load('prior.json')
  assert.equal((await project('migrated.json')).studio_version,'0.1.4')
 }
 const before=await project(locale+'-initial.json')
 const n=posts.length
 const ink=async color=>style('fill').evaluate((el,c)=>{el.value=c;el.dispatchEvent(new Event('input',{bubbles:true}))},color)
 await hit('expectedTitle:').dblclick()
 await $('#inlineText').fill('Expected product size');await p.keyboard.press('Enter')
 await style('font').selectOption('Times New Roman');await style('size').fill('14')
 await style('bold').check();await style('italic').check();await ink('#ffcf82')
 assert.equal(await art('expectedTitle:').textContent(),'Expected product size')
 await checkView('expected');await shot(locale+'-expected')
 await hit('unit:M').click()
 await style('font').selectOption('Verdana');await style('size').fill('16');await ink('#68e1cf')
 await style('italic').check()
 await checkView('unit');await shot(locale+'-unit')
 assert.equal(await art('expectedTitle:').getAttribute('fill'),'#ffcf82')
 assert.equal(await art('unit:M').getAttribute('fill'),'#68e1cf')
 assert.equal(await art('unit:M').textContent(),'bp')
 for(const id of ['unit:M','expectedTitle:']){
  await hit(id).click();await style('hidden').check();assert.equal(await art(id).count(),0)
  await click('undo');await art(id).waitFor()
  await click('redo');await art(id).waitFor({state:'detached'})
  await click('layers');await $('[data-hidden="'+id+'"]').click();await $('#resetObject').click()
  await art(id).waitFor();await click('undo');await click('undo');await art(id).waitFor()
 }
 const boxes=await p.evaluate(()=>[...document.querySelectorAll('#art text')].map(e=>({id:e.dataset.object,...e.getBoundingClientRect().toJSON()})))
 for(const a of boxes.filter(el=>['expectedTitle:','unit:M'].includes(el.id))){
  assert(a.left>=0)
  for(const b of boxes)if(a!==b)assert(a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top,a.id+' overlaps '+b.id)
 }
 assert.equal(n,posts.length)
 await hit('label:1').click();await $('[data-field="l.label"]').fill('样品 A')
 await hit('unit:M').click();await click('plus')
 const zoom=await $('#percent').textContent()
 const a=await project(locale+'-a.json')
 assert.deepEqual(a.scene.image.slice(2),before.scene.image.slice(2))
 assert.deepEqual(a.panels[0].ladder_ticks,before.panels[0].ladder_ticks)
 const render=async suffix=>{
  for(const fmt of ['PNG','SVG','PDF']){
   await click('export')
   await save('out:'+fmt,locale+'-'+suffix+'.'+fmt.toLowerCase())
  }
 }
 await render('a')
 const other=locale==='en-US'?'zh-CN':'en-US'
 const postCount=posts.length
 await $('#language').selectOption(other)
 assert.equal(await lang(),other);assert.equal(await $('#percent').textContent(),zoom)
 assert.equal(await style('fill').inputValue(),'#68e1cf')
 assert.equal(posts.length,postCount)
 assert.deepEqual(await project(locale+'-b.json'),a)
 await render('b')
 await load(locale+'-a.json')
 const reopened=await project(locale+'-reopen.json')
 assert.deepEqual(reopened.scene,a.scene);assert.deepEqual(reopened.editor,a.editor)
 await p.reload();await $('#art text').waitFor();assert.equal(await lang(),other)
 assert.deepEqual(errors,[])
 console.log(locale,'PASS styles, layout, history, switch, reload, project and export')
 await p.close()
}
;(async()=>{
 const b=await chromium.launch({channel:process.env.BROWSER_CHANNEL||'msedge'})
 try{for(const l of ['en-US','zh-CN'])await check(b,l)}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
