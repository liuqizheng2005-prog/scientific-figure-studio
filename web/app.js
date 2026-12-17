import {ui,localize,themeName,ladderHint,laneKind} from './i18n.js'
import {showAlignment} from './straighten.js'
import {icon} from './icons.js'
import {names,lines,override,kindOfObject,panel,renameGroup} from './objects.js'
import {layout,visible,clamp,axis} from './layout.js'
import {createSheet,poorContrast} from './sheet.js'
import {frame,transformed,outsideCount,uid,lane,fields,kinds,kindOf,changeKind,blank,candidates,saveProject,restore,validate} from './project.js'
const $=s=>document.querySelector(s)
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const btn=(act,label,cls='outline')=>'<button class="'+cls+'" data-do="'+act+'">'+label+'</button>'
const opts=(items,val)=>items.map(([k,v])=>'<option value="'+esc(k)+'" '+(String(k)===String(val)?'selected':'')+'>'+esc(v)+'</option>').join('')
const round=v=>Math.round(v*10)/10
const settings=await fetch('/settings').then(r=>r.json())
document.title+=' · v'+settings.version
const board=$('#board'),paper=$('#paper'),modal=$('#modal')
let d,asset,scene,selected='',tool='select',zoom=1,dx=0,dy=0,drag,tab='properties',guides=false,dirty=false,busy=false,toastTimer,saveTimer,pending
let chosen=[],styleScope='object'
let undo=[],redo=[],cache=new Map(),editing=null,groupStart=null
localize()
function renderTools(){
const tools={select:ui.select,lane:ui.laneAlt,marker:'Marker',group:ui.bracket,text:ui.text,pan:ui.pan,zoom:ui.zoom}
$('#tools').innerHTML=Object.entries(tools).map(([k,v])=>(k==='pan'?'<hr>':'')+'<button data-tool="'+k+'">'+icon(k)+v+'</button>').join('')
}
renderTools()
const stored=(k,fallback)=>{try{return JSON.parse(localStorage.getItem('sfs.'+k))||fallback}catch{return fallback}}
const saveLocal=(k,v)=>localStorage.setItem('sfs.'+k,JSON.stringify(v))
const demoMarker={name:'Simulated ladder · 8 bands',maker:'Simulated',model:'SIM-8',bp:[5000,4000,3000,2000,1500,750,500,250],bright:'1500',source:'Simulation',note:'For simulated gels only'}
function toast(s,time=3400){clearTimeout(toastTimer);$('#toast').textContent=s;$('#toast').hidden=!s;toastTimer=setTimeout(()=>$('#toast').hidden=true,time)}
function dialog(title,body,wide=false){
 $('#dialog').innerHTML='<div class="row"><h2>'+title+'</h2>'+btn('close',icon('close'),'')+'</div>'+body
 modal.classList.toggle('wide',wide);if(!modal.open)modal.showModal()
}
const confirmBox=(title,body,action,yes=ui.ok)=>{
 dialog(title,'<p>'+esc(body)+'</p><div class="flex">'+btn('close',ui.cancel)+btn('ok',yes,'primary')+'</div>')
 $('[data-do=ok]').onclick=()=>{modal.close();run(action)}
}
async function run(fn){
 try{await fn()}catch(e){if(e instanceof SyntaxError)e=new Error(ui.invalid_json);toast(e.message,6000);if(modal.open){let p=$('#err')||document.createElement('p');p.id='err';p.className='warn';p.textContent=e.message;$('#dialog').append(p)}}
}
async function post(url,body){
 const r=await fetch(url,{method:'POST',body,headers:{'X-Studio':'1'}}).catch(()=>{throw Error(ui.server_unreachable)})
 if(!r.ok){
   const failure=await r.json().catch(()=>({}))
   throw Error(ui[failure.code]||ui.request_failed)
 }
 return r
}
const to64=blob=>new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(blob)})
function lock(v){busy=v;document.body.style.cursor=v?'progress':'';document.querySelector('main').inert=v;$('nav').inert=v;$('header').inert=v}
async function inspect(a,rotation=0,crop=null,detect=true,count=0,spec=null){
 return (await post('/inspect?r='+rotation+'&crop='+JSON.stringify(crop)+'&detect='+Number(detect)+'&count='+count+'&spec='+encodeURIComponent(JSON.stringify(spec)),a.blob)).json()
}
async function load(blob,name,project=null){
 lock(true)
 try{
  if(blob.size>40*1024**2)throw Error(ui.theFileLimitIsMb)
  const a={name:name.split(/[\\/]/).pop(),blob,original:project?.original||await to64(blob)}
  const r=await inspect(a,0,null,!project)
  a.meta=r.meta;a.preview=r.preview
  const next=project?restore(project,a,settings):blank(a.meta,a.name)
  if(!project)candidates(next,r)
  const key=keyFor(next)
  const initial=JSON.stringify([0,...a.meta.crop_px])
  const pic=key===initial?r:await inspect(a,next.rotation,next.crop,false)
  layout(next,settings.styles[next.style])
  cache=new Map([[initial,r.preview],[key,pic.preview]])
  asset=a;d=next;chosen=[];undo=[];redo=[];pending=null;editing=null
  $('#photo').setAttribute('href',pic.preview)
  selected=d.sim&&d.lanes[2]?'l'+d.lanes[2].id:''
  tab='properties';zoom=1;dx=dy=0;setTool('select')
  dirty=!project;autosave();refresh()
  if(!project)toast(ui.detected+d.lanes.length+ui.candidateLanesIn+r.ms+ui.msCheckLanePositionsAnd)
 }finally{lock(false)}
}
async function openProject(p){
 if(p.original){
   if(typeof p.original!=='string'||p.original.length>57000000)throw Error(ui.projectExceedsTheSizeLimit)
   const bytes=Uint8Array.from(atob(p.original),c=>c.charCodeAt(0))
   await load(new Blob([bytes]),p.panels[0].source.path,p)
 }else{
  if(!p.panels?.[0]?.source)throw Error(ui.unsupportedProjectFile)
  pending=p
  dialog(ui.linkOriginalGelImage,'<p>'+ui.thisConfigurationRequiresTheOriginal+esc(p.panels[0].source.path.split(/[\\/]/).pop())+ui.theChecksumWillBeVerified+'</p>'+btn('link',ui.selectOriginalImage,'primary'))
 }
}
async function example(){
 const p=await fetch('/example.json').then(r=>r.json())
 await load(await fetch('/simulated.png').then(r=>r.blob()),'simulated.png',p)
}
function keyFor(s){return JSON.stringify([s.rotation,...s.crop])}
async function picture(next){
 const key=keyFor(next)
 if(!cache.has(key)){
  lock(true)
  try{
   const r=await inspect(asset,next.rotation,next.crop,false)
   if(cache.size>=5)cache.delete(cache.keys().next().value)
   cache.set(key,r.preview)
  }finally{lock(false)}
 }
 $('#photo').setAttribute('href',cache.get(key))
}
function autosave(){
 clearTimeout(saveTimer)
 $('#saved').textContent=dirty?ui.unsavedChanges:ui.projectLoaded
 saveTimer=setTimeout(()=>{
  try{
   if(asset.original.length>3100000)throw Error()
   if(sessionStorage.sfsHash!==asset.meta.sha256){
    sessionStorage.removeItem('sfsOriginal');sessionStorage.sfsOriginal=asset.original;sessionStorage.sfsHash=asset.meta.sha256
   }
   const p=project();delete p.original;delete p.scene
   sessionStorage.sfs=JSON.stringify(p)
   $('#saved').textContent=dirty?ui.draftSavedInThisTab:ui.projectLoaded
  }catch{
   sessionStorage.removeItem('sfs')
   $('#saved').textContent=ui.largeFileSaveYourProject
  }
 },350)
}
const project=()=>saveProject(d,asset,scene,settings.version)
function checkpoint(){undo.push(structuredClone(d));if(undo.length>70)undo.shift();redo=[];dirty=true;editing=null}
function change(fn){checkpoint();fn();refresh();autosave()}
async function historyMove(from,to){
 if(!from.length)return
 const next=from.at(-1)
 if(keyFor(next)!==keyFor(d))await picture(next)
 to.push(d);d=from.pop();editing=null;dirty=true;selected='';chosen=[];setTool('select');refresh();autosave()
}
function current(){
 const id=selected.slice(1),type=selected[0]
 const l=d.lanes.find(l=>type==='b'?l.ticks.some(b=>b.id===id):l.id===id)
 return {type,l,b:type==='b'?l?.ticks.find(b=>b.id===id):null,n:type==='n'?d.notes.find(n=>n.id===id):null}
}
function fit(){
 const z=Math.min(board.clientWidth/scene.w,board.clientHeight/scene.h)*zoom
 Object.assign(paper.style,{width:scene.w*z+'px',height:scene.h*z+'px',left:'calc(50% + '+dx+'px)',top:'calc(50% + '+dy+'px)'})
 $('#percent').textContent=Math.round(zoom*100)+'%'
}
function draw(){
 const t=settings.styles[d.style];scene=layout(d,t)
 const [x,y,w,h]=scene.image
 paper.setAttribute('viewBox','0 0 '+scene.w+' '+scene.h)
 for(const [id,arr] of [['bg',[0,0,scene.w,scene.h]],['photo',scene.image]]){
  ;['x','y','width','height'].forEach((k,i)=>$('#'+id).setAttribute(k,arr[i]))
 }
 $('#bg').setAttribute('fill',t.canvas)
 $('#art').setAttribute('font-family',d.font+', sans-serif')
 const dash=o=>o.dash==='dashed'?[3.7*o.lw,1.6*o.lw].join(' '):o.dash==='dotted'?[o.lw,1.65*o.lw].join(' '):'none'
 $('#art').innerHTML=scene.items.map(o=>o.text!==undefined?
  '<text data-object="'+esc(o.oid)+'" font-family="'+esc(o.font||d.font)+', sans-serif" font-style="'+(o.italic?'italic':'normal')+'" x="'+o.x+'" y="'+o.y+'" text-anchor="'+({left:'start',right:'end',center:'middle'})[o.align]+'" dominant-baseline="central" font-size="'+o.size+'" font-weight="'+(o.bold?700:400)+'" fill="'+esc(o.fill)+'">'+esc(o.text)+'</text>':
  '<polyline data-object="'+esc(o.oid)+'" stroke-dasharray="'+dash(o)+'" fill="none" stroke="'+esc(o.fill)+'" stroke-width="'+o.lw+'" points="'+o.points.join(' ')+'"/>').join('')
 const {l,type}=current(),S=scene.scale,X=n=>x+(n-d.crop[0])*S
 let overlay=''
 for(const v of visible(d)){
  if(d.horizontal){
   const cy=y+(v.y-d.crop[1])*S,half=Math.min(v.width*S/2,cy-y,y+h-cy)
   if(guides||v===l)overlay+='<rect pointer-events="none" x="'+x+'" y="'+(cy-half)+'" width="'+w+'" height="'+2*half+'" fill="none" stroke="#55ede3" stroke-dasharray="4 3"/>'
   continue
  }
  const cx=X(v.x),a=Math.min(v.width*S/2,cx-x,x+w-cx),sel=v===l
  if(guides||sel||tool==='group')overlay+='<rect x="'+(cx-a)+'" width="'+(2*a)+'" y="'+y+'" height="'+h+'" stroke="'+(sel?'#55ede3':'#a6c3dd')+'" fill="#5be3de" fill-opacity="'+(sel?.055:0)+'" stroke-width=".8" stroke-dasharray="4 3" pointer-events="none"/>'
  if(sel)overlay+='<circle cx="'+cx+'" cy="'+y+'" r="3.4" fill="#55ede3" stroke="#142d3d" pointer-events="none"/>'
 }
 for(const q of scene.hits){
  const sel=selected===q.key
  const focused=chosen.includes(q.oid),kind=kindOfObject(q.oid)
  const box=kind!=='guide'||tool==='select'?q:d.horizontal?{...q,h:8}:{...q,x:q.cx<x+w/2?q.x:q.x+q.w-8,w:8}
  const cursor=lines.includes(kind)?'pointer':'text'
  overlay+='<rect data-key="'+esc(q.key)+'" data-oid="'+esc(q.oid)+'" x="'+box.x+'" y="'+box.y+'" width="'+box.w+'" height="'+box.h+'" fill="transparent" style="cursor:'+cursor+'"/>'
  if(focused)overlay+='<rect pointer-events="none" x="'+(q.x-1)+'" y="'+(q.y-.6)+'" width="'+(q.w+2)+'" height="'+(q.h+1.2)+'" rx="1" fill="#6990ff20" stroke="#809bff" stroke-width="1.7" vector-effect="non-scaling-stroke"/>'
  if(q.cy&&(sel||tool==='marker'||(l&&l.ticks.some(b=>'b'+b.id===q.key)))){
    overlay+='<circle data-key="'+esc(q.key)+'" cx="'+q.cx+'" cy="'+q.cy+'" r="4" fill="#163544" fill-opacity=".45" stroke="'+(sel?'#ffd166':'#5aeee0')+'" style="cursor:ns-resize"/>'
    if(sel)overlay+='<path d="M'+q.x+' '+q.cy+' H'+q.cx+'" stroke="#ffd166" stroke-width=".8" stroke-dasharray="2 2" pointer-events="none"/>'
  }
 }
 $('#ui').innerHTML=overlay
 fit()
 $('#status').textContent=themeName(d.style)+'    ·    '+visible(d).length+ui.lanes
 $('#dims').textContent=(d.crop[2]-d.crop[0])+' × '+(d.crop[3]-d.crop[1])+' px'
 $('[data-do=undo]').disabled=!undo.length;$('[data-do=redo]').disabled=!redo.length
}
function refresh(focus=false){
 if(!selected)chosen=[]
 $('#name').value=d.name
 $('#filename').textContent=asset.name
 $('#kind').textContent=d.sim?ui.simulation:ui.localImage
 draw();props();sheet.sync(current().l?.id,focus)
}
function setTool(k){
 tool=k;groupStart=null
 document.querySelectorAll('[data-tool]').forEach(b=>b.classList.toggle('active',k===b.dataset.tool))
 board.style.cursor=({select:'default',pan:'grab',zoom:'zoom-in',text:'text'})[k]||'crosshair'
 toolNotice()
 if(d)draw()
}
function toolNotice(){
 const k=tool
 const msg={anchors:ui.clickTheFirstAndLast,lane:ui.clickToAddALane,marker:ui.clickABandToAdd,group:ui.clickTheFirstAndLastAlt,text:ui.clickTheGelToAdd,crop:ui.dragAroundTheAreaTo,zoom:ui.clickToZoomInAlt}[k]
 $('#notice').hidden=!msg;$('#notice').textContent=msg||''
}
const input=(key,label,value,type='text',attrs='')=>'<label>'+label+'<input data-field="'+key+'" type="'+type+'" value="'+esc(value)+'" maxlength="100" '+attrs+'></label>'
const select=(key,label,items,value)=>'<label>'+label+'<select data-field="'+key+'">'+opts(items,value)+'</select></label>'
const block=html=>'<section class="block">'+html+'</section>'
const wide=(action,text)=>btn(action,text,'outline wide')
const markers=()=>{
 const records=[...(d.sim?[demoMarker]:[]),...stored('markers',[])]
 for(const {marker} of d.lanes)if(marker&&!records.some(p=>p.name===marker.name&&String(p.bp)===String(marker.bp)))records.push(marker)
 return records
}
function props(){
 const {type,l,b,n}=current(),ls=visible(d),style=settings.styles[d.style]
 document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('active',x.dataset.do===tab))
 const list=(key,label)=>'<div class="row"><button data-pick="'+esc(key)+'">'+esc(label)+'</button>'+btn('del:'+esc(key),icon('trash'),'')+'</div>'
 const focused=scene.objects.find(o=>o.id===chosen.at(-1)&&o.key===selected)
 if(tab==='layers'){
  const hidden=scene.objects.filter(o=>o.style.hidden)
  $('#props').innerHTML=(hidden.length?block('<h3>'+ui.hiddenSelectToEdit+'</h3>'+hidden.map(o=>'<button class="outline" data-hidden="'+esc(o.id)+'">'+names[o.kind]+' '+esc(d.lanes.find(v=>'l'+v.id===o.key)?.label||'')+'</button>').join('')):'')+block('<h3>'+ui.annotations+'</h3>'+list('title',d.title)+ls.map(v=>list('l'+v.id,v.label||ui.laneAltLabel+(ls.indexOf(v)+1))+v.ticks.map(t=>list('b'+t.id,'↳ ' +esc(t.bp||'?')+' bp')).join('')).join('')+d.notes.map(v=>list('n'+v.id,v.text)).join(''))+block('<h3>'+ui.originalGelLocked+'</h3><p>'+ui.deletingAnnotationsLeavesTheSource+'</p>')
  return
 }
 const del='<div class="spacer"></div>'+btn('delete',focused?(b?ui.deleteTick:n?ui.deleteText:type==='g'?ui.ungroup:ui.deleteLane):icon('trash'),'danger')
 let body=(focused?panel(styleScope==='type'?{...focused,style:focused.typeStyle}:focused,chosen.length,styleScope,esc,opts):'')+block('<h3>'+ui.figureStyle+'</h3><div class="flex"><span class="styleDot" style="background:'+style.canvas+'"></span><select class="selectstyle" data-field="d.style">'+opts(Object.entries(settings.styles).map(([k,v])=>[k,themeName(k)]),d.style)+'</select></div>')
 if(!d.reviewed){
  const s=d.suggestion||{}
  body+=block('<h3>'+ui.checkCandidateLanes+'</h3><p>'+ls.length+ui.lanesAlt+(s.rotation==null?ui.orientationUncertain:s.rotation?ui.suggestedClockwiseRotation+esc(s.rotation)+'°':ui.checkOrientation)+ui.lowConfidenceLanes+ls.filter(l=>l.low).length+ui.weakOrEmptyLanesMay+(s.flags?.length?ui.checkForGlareSaturationOr:'')+'</p>'+('<p>'+ui.checkOrientationAndTiltBefore+'</p>')+wide('review',ui.confirmLanePositions))
 }
 const outside=outsideCount(d)
 if(outside)body+=block('<p class="warn">'+outside+ui.annotationsOutsideTheCropAre+'</p>'+wide('uncrop',ui.restoreCrop))
 if(scene.objects.some(o=>!o.style.hidden&&o.kind!=='note'&&poorContrast(o.style.fill,style.canvas)))
  body+=block('<p class="warn">'+ui.someLabelsHaveLowContrast+'</p>')
 if(scene.warnings.length)body+=block('<p class="warn">'+scene.warnings.map(key=>ui[key]).join(' · ')+'</p>')
 if(n){
  body+=block('<h3>'+ui.textAnnotation+del+'</h3><div class="stack">'+input('n.text',ui.text,n.text)+input('n.size',ui.fontSizePt,n.size,'number','min="4" max="48"')+input('n.color',ui.colorAlt,n.color,'color')+'</div>')
 }else if(l && type==='g'){
  body+=block('<h3>'+ui.groupBracket+del+'</h3>'+input('l.group',ui.groupNameRenamesTheWhole,l.group)+wide('table',ui.adjustGroupRange))
 }else if(l){
  const marker=l.role==='ladder'
  const laneColor=scene.items.find(o=>o.key==='l'+l.id&&o.role==='brackets')?.fill||style.text
  const colors=[...new Set([...style.groups,'#E8C589','#9AC6BA','#A2C5E6','#D6ABDD','#EE9986',style.text])].slice(0,6)
  body+=block('<h3>'+ui.laneAltLabel+String(ls.indexOf(l)+1).padStart(2,'0')+' <span class="tag">'+(marker?(l.pendingMarker?ui.mUnconfirmed:ui.markerAssigned):l.low&&!d.reviewed?ui.lowConfidence:ui.sample)+'</span>'+del+'</h3><div class="form">'+input('l.label',ui.sampleName,l.label)+select('l.kind',ui.laneType,kinds.map(([id])=>[id,laneKind(id)]),kindOf(l))+
  (!marker?input('l.template',ui.template,l.template)+input('l.primer',ui.primerPair,l.primer)+input('l.expected_bp',ui.expectedSizeBp,l.expected_bp,'number','min="1"')+input('l.group',ui.group,l.group)+input('l.condition',ui.experimentalConditions,l.condition)+input('l.replicate',ui.replicate,l.replicate):'')+
  (d.horizontal?input('l.y',ui.centerYPx,round(l.y),'number','min="'+d.crop[1]+'" max="'+(d.crop[3]-.1)+'" step="0.1"'):input('l.x',ui.centerXPx,round(l.x),'number','min="'+d.crop[0]+'" max="'+(d.crop[2]-.1)+'" step="0.1"'))+input('l.width',ui.widthPx,round(l.width),'number','min="1" max="'+(d.crop[2]-d.crop[0])+'"')+
  '<div class="full"><label>'+ui.laneColorObjectOverridesTake+'</label><div class="swatches">'+colors.map(c=>'<button title="'+c+'" class="'+(c===laneColor?'chosen':'')+'" data-color="'+c+'" style="background:'+c+'"></button>').join('')+'<input type="color" aria-label="'+ui.customColor+'" data-field="l.color" value="'+esc(laneColor)+'"></div></div></div>')
  if(!marker)body+=block('<div class="pair">'+btn('jump',ui.centerLane)+btn('head',ui.zoomToHeader)+btn('enlarge',ui.zoomToLane)+btn('merge',ui.mergeNearest)+'</div>')
  if(marker){
   const preset=markers().findIndex(p=>l.marker&&p.name===l.marker.name&&String(p.bp)===String(l.marker.bp))
   body+=block('<div class="stack"><label>'+ui.dnaLadder+'<select id="markerPreset">'+opts([['',ui.chooseALadderOrEnter],...markers().map((p,i)=>[i,p.name])],preset<0?'':preset)+'</select></label>'+
    btn('assistant',ui.detectMatchBands,'primary')+'<div class="pair">'+btn('library',ui.manageLadders)+btn('newMarker',ui.addLadder)+'</div>'+
    (l.pendingMarker?btn('accept',ui.confirmAsMarker):'')+'</div>')
   body+=block('<h3>'+ui.ticks+'<span class="tag">'+l.ticks.length+'</span></h3><div class="stack">'+
    (b?'<div class="pair">'+input('b.bp',ui.sizeBp,b.bp,'number','min="1"')+(d.horizontal?input('b.x',ui.xPositionPx,round(b.x),'number','step="0.1" min="'+d.crop[0]+'" max="'+(d.crop[2]-.1)+'"'):input('b.y',ui.yPositionPx,round(b.y),'number','step="0.1" min="'+d.crop[1]+'" max="'+(d.crop[3]-.1)+'"'))+'</div>':'')+
    '<p>'+ui.selectANumberOrDot+'</p>'+
    btn('moreTick',ui.markABand)+(b?btn('removeBand',ui.deleteThisTick,'danger'):'')+
    l.ticks.slice().sort((a,b)=>d.horizontal?a.x-b.x:a.y-b.y).map(t=>'<button class="'+(b===t?'on':'outline')+'" data-pick="b'+esc(t.id)+'">' +esc(t.bp||'?')+' bp　·　'+(d.horizontal?'X '+round(t.x):'Y '+round(t.y))+'</button>').join('')+'</div>')
  }
 }else{
  body+=block('<h3>'+ui.figureDetails+'</h3><div class="stack">'+input('d.title',ui.experimentTitle,d.title)+'<p>'+ui.selectALaneToEdit+'</p>'+btn('table',ui.editLaneTable)+'</div>')
 }
 body+=block('<details '+(!l&&!n?'open':'')+'><summary>'+ui.layoutType+'</summary><div class="form"><div class="full">'+input('d.title',ui.figureTitle,d.title)+'</div>'+select('d.font',ui.font,['Arial','Helvetica','Verdana','Times New Roman','DejaVu Sans'].map(x=>[x,x]),d.font)+input('d.size',ui.fontScale,d.size,'number','min="55" max="150"')+input('d.gap',ui.rowGapPt,d.gap,'number','min="0" max="12"')+input('d.bracket',ui.bracketHeight,d.bracket,'number','min="1" max="12"')+'</div>'+wide('format',ui.resetLayout)+wide('resetStyles',ui.resetAllStyles)+'</details>')
 body+=block('<p>'+ui.originalGelLockedAnnotationsOnly+'</p>'+wide('uncrop',ui.resetCrop))
 $('#props').innerHTML=body
}
function fieldEdit(el){
 const key=el.dataset.field
 if(!key)return
 const [kind,k]=key.split('.'),{l,b,n,type}=current(),obj={d,l,b,n}[kind]
 if(!obj)return
 if(editing!==el){checkpoint();editing=el;if(k==='group'&&type==='g')renaming=d.lanes.filter(x=>x.group===obj.group)}
 let v=el.value
 if(el.type==='number'){
   if(!v&&k!=='bp'&&k!=='expected_bp')return
   if(v)v=clamp(+v,+el.min,+(el.max||1e9))
 }
 if(k==='group'&&type==='g'){
   renameGroup(d,l.group,v)
   for(const other of renaming)other.group=v
 }
 if(k==='kind'){changeKind(l,v);selected='l'+l.id}
 if(kind==='b')obj.auto=false
 if(key==='d.style')sheet.restyle(settings.styles[v].canvas)
 if(key==='l.color'&&d.autoPalette)delete d.autoPalette['l:'+l.id]
 if(k===axis(d)&&kind==='l')shiftLane(l,v-l[k])
 obj[k]=v;draw();sheet.sync(current().l?.id);autosave()
 if(el.tagName==='SELECT')props()
}
$('#props').oninput=e=>{
 const el=e.target,k=el.dataset.style
 if(!k)return fieldEdit(el)
 let value=el.type==='checkbox'?el.checked:el.value
 if(el.type==='number'){
  if(!value||+value<+el.min||+value>+el.max)return
  value=+value
 }
 if(editing!==el){checkpoint();editing=el}
 for(const id of chosen)override(d,id,{[k]:value},styleScope==='type')
 draw();sheet.sync(current().l?.id);autosave()
}
$('#props').onchange=e=>{
 if(e.target.id==='styleScope'){styleScope=e.target.value;props()}
 else if(e.target.dataset.style==='hidden')props()
}
$('#props').onclick=e=>{
 if(e.target.id==='resetObject')change(()=>{
  for(const id of chosen){
   if(styleScope==='type')for(const key of Object.keys(d.objectStyles||{})){
    if(kindOfObject(key)===kindOfObject(id))override(d,key,null)
   }
   override(d,id,null,styleScope==='type')
  }
 })
 if(e.target.dataset.hidden){
  const obj=scene.objects.find(o=>o.id===e.target.dataset.hidden)
  if(obj)pick(obj.key,obj.id)
 }
}
$('#props').onfocusout=e=>{
 editing=null
 const el=e.target
 if(el.type==='number'&&el.dataset.field){
  const [kind,k]=el.dataset.field.split('.')
  const value=({d,...current()})[kind]?.[k]
  if(value!==undefined)el.value=value===''?'':round(value)
 }
}
$('#name').oninput=e=>{if(editing!==e.target){checkpoint();editing=e.target}d.name=e.target.value;autosave();draw()}
$('#name').onblur=()=>editing=null
function remove(){
 const {type,l,b,n}=current()
 if(!selected)return
 change(()=>{
  if(type==='title')d.title=''
  else if(n)d.notes=d.notes.filter(v=>v!==n)
  else if(b)l.ticks=l.ticks.filter(v=>v!==b)
  else if(type==='g'&&l){const name=l.group;for(const v of d.lanes)if(v.group===name)v.group=''}
  else if(l)d.lanes=d.lanes.filter(v=>v!==l)
  selected=b?'l'+l.id:''
 })
}
function pick(k,id,extend=false){
 const same=id&&extend&&chosen.length&&kindOfObject(chosen[0])===kindOfObject(id)
 chosen=same?(chosen.includes(id)?chosen.filter(v=>v!==id):chosen.concat(id)):id?[id]:[]
 styleScope='object'
 if(k!==selected||id)$('#props').scrollTop=0
 selected=scene.objects.find(o=>o.id===chosen.at(-1))?.key||k
 tab='properties';refresh(true)
}
function shiftLane(l,delta){
 const a=axis(d)
 for(const t of [...l.ticks,...(l.previousTicks||[])])if(t[a]!=null)t[a]+=delta
 for(const p of l.bandPoints||[])p[+!!d.horizontal]+=delta
 l[a]+=delta
}
let lastClick
function inline(id,box){
 const obj=scene.objects.find(o=>o.id===id)
 if(!obj||lines.includes(obj.kind))return
 const {l,n,b}=current(),k=obj.kind
 if(k==='unit')return toast(ui.unitHelp)
 const target=k==='title'||k==='expectedTitle'?d:k==='note'?n:k==='tick'?b:l
 const field=k==='note'?'text':k==='tick'?'bp':k
 if(!target)return
 const input=document.createElement('input')
 input.id='inlineText';input.value=target[field]??(k==='expectedTitle'?'Expected':'');input.maxLength=100
 const width=Math.min(380,Math.max(145,box.width+40))
 Object.assign(input.style,{left:clamp(box.x+(box.width-width)/2,4,innerWidth-width-4)+'px',top:clamp(box.y+box.height/2-18,4,innerHeight-42)+'px',width:width+'px'})
 document.body.append(input)
 const old=input.value;let cancel=false
 input.onkeydown=e=>{
  e.stopPropagation()
  if(e.key==='Escape'||e.key==='Enter'){cancel=e.key==='Escape';input.blur()}
 }
 input.onblur=()=>{
  const text=input.value.trim();input.remove()
  if(cancel||text===old)return
  if(k==='expectedTitle'&&!text)return toast(ui.badHeading)
  const numeric=['bp','expected_bp'].includes(field)
  if(numeric&&text&&(!/^[1-9][0-9]*$/.test(text)||!Number.isSafeInteger(+text)))return toast(ui.enterAPositiveIntegerIn)
  change(()=>{
   if(k==='group'){
    renameGroup(d,old,text)
    for(const lane of d.lanes)if(lane.group===old)lane.group=text
    chosen=['group:'+text]
   }else target[field]=numeric&&text?+text:text
   if(b)b.auto=false
  })
 }
 input.focus();input.select()
}
function point(e){
 const p=paper.createSVGPoint();p.x=e.clientX;p.y=e.clientY
 const q=p.matrixTransform(paper.getScreenCTM().inverse()),[x,y]=scene.image
 return {cx:q.x,cy:q.y,x:d.crop[0]+(q.x-x)/scene.scale,y:d.crop[1]+(q.y-y)/scene.scale}
}
function inside(p){const [a,b,c,f]=d.crop;return p.x>=a&&p.x<c&&p.y>=b&&p.y<f}
function addTick(l,y,x){
 if(l.role!=='ladder'){
   changeKind(l,'ladder');l.ticks=[]
 }
 const b={x,y,bp:'',id:uid()};l.ticks.push(b);selected='b'+b.id
}
board.onpointerdown=e=>{
 $('#inlineText')?.blur()
 if(e.button!==0&&e.button!==1)return
 e.preventDefault()
 const p=point(e),on=inside(p),ls=visible(d),coord=axis(d),near=ls.toSorted((a,b)=>Math.abs(a[coord]-p[coord])-Math.abs(b[coord]-p[coord]))[0]
 const hit=e.target.dataset.key
 
 let k=tool
 if(e.button===1||space)k='pan'
 if(k==='zoom'){magnify(e.altKey?.8:1.25,e);return}
 if(d.horizontal&&['anchors','lane','marker'].includes(k))return toast(ui.rotateTheLanesUprightBefore)
 if(k==='anchors'){if(on)anchorClick(p.x);return}
 if(k==='lane'&&on){
  const l=lane(p.x,'L'+(ls.length+1),near?.width||Math.max(5,(d.crop[2]-d.crop[0])*.068))
  change(()=>{d.lanes.push(l);selected='l'+l.id;tab='properties'});setTool('select');return
 }
 if(k==='text'&&on){
  const n={id:uid(),x:p.x,y:p.y,text:'Text',size:12,color:'#FFFFFF'}
  change(()=>{d.notes.push(n);selected='n'+n.id;tab='properties'});setTool('select');$('[data-field="n.text"]').select();return
 }
 if(k==='marker'&&on&&!hit?.startsWith('b')){
   const l=current().l
   if(l?.role==='ladder'&&Math.abs(p.x-l.x)>l.width*.68)return toast(ui.clickInsideTheSelectedMarker)
   const v=l?.role==='ladder'?l:near&&Math.abs(near.x-p.x)<near.width*.65?near:lane(p.x,'M',(d.crop[2]-d.crop[0])*.06)
   const act=()=>change(()=>{if(!d.lanes.includes(v))d.lanes.push(v);addTick(v,p.y,p.x);tab='properties'})
   if(v.role!=='ladder'&&d.lanes.includes(v))confirmBox(ui.convertToAMarkerLane,ui.thisHidesTheExpectedSize,act)
   else act()
   return
 }
 if(k==='group'&&near){
   if(!groupStart){groupStart=near;pick('l'+near.id);$('#notice').textContent=ui.clickTheLastLaneClick;return}
   const range=[ls.indexOf(groupStart),ls.indexOf(near)].sort((a,b)=>a-b)
   const first=ls[range[0]]
   let num=1;while(ls.some(v=>v.group==='Group '+num))num++
   const group='Group '+num
   change(()=>{for(const v of ls.slice(range[0],range[1]+1))v.group=group})
   setTool('select');pick('g'+first.id);$('[data-field="l.group"]').select();return
 }
 if(k==='crop'&&!on)return
 if(k!=='pan'&&k!=='crop'){
   const key=hit||(on&&near&&Math.abs(p[coord]-near[coord])<near.width*.7?'l'+near.id:'')
   const oid=e.target.dataset.oid
   const double=oid&&!e.shiftKey&&lastClick?.oid===oid&&e.timeStamp-lastClick.time<430
   lastClick=double?null:{oid,time:e.timeStamp}
   const bounds=e.target.getBoundingClientRect()
   pick(key,oid,e.shiftKey)
   if(double)return inline(oid,bounds)
   if(e.shiftKey||oid&&lines.includes(kindOfObject(oid)))return
   k=key[0]
   if(!['b','l','n'].includes(k))return
 }
 drag={k,p,px:e.clientX,py:e.clientY,dx,dy,original:structuredClone(current()),moved:false}
 if(k==='b'){
  drag.targets=Array.from($('#art').children).filter((_,i)=>scene.items[i].key===selected)
  drag.targets.push(...Array.from($('#ui').children).filter(node=>node.dataset.key===selected||node.tagName==='path'))
 }
 board.setPointerCapture(e.pointerId)
}
board.onpointermove=e=>{
 const p=point(e)
 $('#xy').textContent=inside(p)?'X '+Math.round(p.x)+'   Y '+Math.round(p.y):''
 if(!drag)return
 const a=drag,k=a.k
 if(!a.moved&&Math.abs(e.clientX-a.px)+Math.abs(e.clientY-a.py)<2)return
 if(!a.moved&&!['pan','crop'].includes(k))checkpoint()
 a.moved=true
 if(k==='pan'){dx=a.dx+e.clientX-a.px;dy=a.dy+e.clientY-a.py;fit();return}
 const {l,n,b}=current(),[x0,y0,x1,y1]=d.crop
 if(k==='crop'){
   const x=clamp(p.x,x0,x1),y=clamp(p.y,y0,y1)
   a.box=[Math.min(a.p.x,x),Math.min(a.p.y,y),Math.max(a.p.x,x),Math.max(a.p.y,y)].map(Math.round)
   cropGuide(a.box);return
 }
 if(k==='l'){
  const u=axis(d)
  shiftLane(l,clamp(a.original.l[u]+p[u]-a.p[u],d.horizontal?y0+.1:x0+.1,d.horizontal?y1-.1:x1-.1)-l[u])
 }
 if(k==='b'){
  if(d.horizontal){b.auto=false;b.x=clamp(a.original.b.x+p.x-a.p.x,x0+.1,x1-.1);draw();return}
  b.auto=false;b.y=clamp(a.original.b.y+p.y-a.p.y,y0,y1-.1)
  const dy=(b.y-a.original.b.y)*scene.scale
  // During drag only move this tick's vector objects. Reflow on release.
  a.targets.forEach(node=>node.setAttribute('transform','translate(0 '+dy+')'))
  const field=$('[data-field="b.y"]')
  if(field)field.value=round(b.y)
  return
 }
 if(k==='n'){n.x=clamp(a.original.n.x+p.x-a.p.x,x0,x1-.1);n.y=clamp(a.original.n.y+p.y-a.p.y,y0,y1-.1)}
 draw()
}
board.onpointerup=e=>{
 const a=drag;drag=null
 if(a?.k==='crop'&&a.box)run(()=>cropTo(a.box))
 else if(a?.moved&&a.k!=='pan'){draw();props();sheet.sync(current().l?.id);autosave()}
}
board.onpointercancel=()=>{drag=null;draw();props();autosave()}
function cropGuide(box){
 const [a,b,c,f]=box,s=scene.scale,[x,y]=scene.image
 $('#ui').innerHTML='<rect x="'+(x+(a-d.crop[0])*s)+'" y="'+(y+(b-d.crop[1])*s)+'" width="'+((c-a)*s)+'" height="'+((f-b)*s)+'" stroke="#67fbe7" stroke-dasharray="5 3" fill="#65ffec" fill-opacity=".12"/>'
}
const baseZoom=()=>Math.min(board.clientWidth/scene.w,board.clientHeight/scene.h)
function magnify(r,e){
 const rect=board.getBoundingClientRect(),px=e?e.clientX-rect.left-rect.width/2:0,py=e?e.clientY-rect.top-rect.height/2:0
 const z=clamp(zoom*r,.1,Math.max(8,6/(baseZoom()*scene.scale)))
 dx=px-(px-dx)*z/zoom;dy=py-(py-dy)*z/zoom;zoom=z;fit()
}
function focusOn(mode){
 const l=current().l,[left,top]=scene.image
 if(mode==='width'){
  zoom=board.clientWidth/(scene.w*baseZoom());dx=0;dy=(scene.h*zoom*baseZoom()-board.clientHeight)/2
 }else if(l){
  if(d.horizontal){
   if(mode==='header')zoom=Math.max(1,board.clientWidth*.64/left/baseZoom())
   if(mode==='lane')zoom=clamp(board.clientHeight/(baseZoom()*scene.scale*l.width*4),1,Math.max(8,6/(baseZoom()*scene.scale)))
   dx=(scene.w/2-(mode==='header'?left*.6:left+scene.image[2]/2))*zoom*baseZoom()
   dy=(scene.h/2-top-(l.y-d.crop[1])*scene.scale)*zoom*baseZoom()
   fit();return
  }
  if(mode==='header')zoom=Math.max(1,board.clientHeight*.64/top/baseZoom())
  if(mode==='lane')zoom=clamp(board.clientWidth/(baseZoom()*scene.scale*l.width*4),1,Math.max(8,6/(baseZoom()*scene.scale)))
  dx=(scene.w/2-left-(l.x-d.crop[0])*scene.scale)*zoom*baseZoom()
  dy=mode==='header'?(scene.h/2-top*.6)*zoom*baseZoom():-top/2*zoom*baseZoom()
 }
 fit()
}
let gesture=0
board.addEventListener('wheel',e=>{
 e.preventDefault()
 if(gesture||drag)return
 const unit=e.deltaMode===1?16:e.deltaMode===2?board.clientHeight:1
 if(e.ctrlKey||e.metaKey)return magnify(Math.exp(clamp(-e.deltaY*unit*.006,-.55,.55)),e)
 if(e.shiftKey&&!e.deltaX)dx-=e.deltaY*unit
 else{dx-=e.deltaX*unit;dy-=e.deltaY*unit}
 fit()
},{passive:false})
for(const phase of ['start','change','end'])board.addEventListener('gesture'+phase,e=>{
 e.preventDefault()
 if(phase==='change'&&gesture)magnify(e.scale/gesture,Number.isFinite(e.clientX)?e:null)
 gesture=phase==='end'?0:e.scale||1
},{passive:false})
new ResizeObserver(()=>{
 if(!scene)return
 // Preserve the inspected scale and center. Fit mode follows the available area.
 if(zoom!==1||dx||dy){
  const old=Number.parseFloat(paper.style.width)/scene.w
  if(old&&baseZoom())zoom=old/baseZoom()
 }
 fit()
}).observe(board)
function full(rotation){
 const f=frame(asset.meta.source_size_px,rotation)
 return [0,0,f.w,f.h]
}
async function cropTo(box){
 if(box[2]-box[0]<24||box[3]-box[1]<24){draw();throw Error(ui.cropTooSmallSelectA)}
 await picture({...d,crop:box})
 change(()=>{d.crop=box;delete d.cropSource;d.log.push('Crop '+box);selected='';d.suggestion=null;zoom=1;dx=dy=0})
 setTool('select')
}
function rotate(r,reset=false,reference=null){
 r=round((r%360+360)%360)%360
 const action=async()=>{
  const next=transformed(d,asset.meta.source_size_px,r,reset,reference)
  if(reference)next.log.at(-1).reference=reference
  await picture(next)
  change(()=>{d=next;selected='';zoom=1;dx=dy=0})
  setTool('select');toast(ui.kept+d.lanes.length+ui.lanesAndTheirAnnotationsCheck)
 }
 if(d.lanes.length||d.notes.length)confirmBox(ui.rotateTheWholeImage,ui.annotationsWillBePreservedThe,action,ui.rotateWithAnnotations)
 else return action()
}
async function detect(count=0,spec=null){
 const act=async()=>{
  lock(true)
  try{
   const r=await inspect(asset,d.rotation,d.crop,true,count,spec)
   change(()=>{selected='';tab='properties';candidates(d,r)})
   toast(ui.detected+d.lanes.length+ui.candidateLanesIn+r.ms+' ms')
  }finally{lock(false)}
 }
 if(d.lanes.length)confirmBox(ui.detectLanesAgainInThis,ui.thisReplacesTheExistingLanes,act,ui.detectAgain)
 else await act()
}
const sheet=createSheet({
 stored,saveLocal,
 get:()=>d,esc,toast,checkpoint,change,confirm:confirmBox,
 currentId:()=>current().l?.id,theme:()=>settings.styles[d.style],
 ink:l=>scene.items.find(o=>o.key==='l'+l.id&&o.role==='brackets')?.fill||settings.styles[d.style].text,
 preview:()=>{draw();props();autosave()},
 select:id=>{chosen=[];selected=id?'l'+id:'';tab='properties';draw();props()},
 history:forward=>run(forward?actions.redo:actions.undo)
})
function table(){sheet.open()}
$('#language').onchange=e=>{
 const saved=$('#saved'),previous=['unsavedChanges','projectLoaded','draftSavedInThisTab','largeFileSaveYourProject','jsonDownloadRequested'].find(k=>ui[k]===saved.textContent)
 const preset=$('#markerPreset')?.value,scroll=$('#props').scrollTop
 const expanded=$('#props details')?.open
 localize(e.target.value)
 renderTools()
 document.querySelector('[data-tool="'+tool+'"]')?.classList.add('active')
 toolNotice()
 if(groupStart)$('#notice').textContent=ui.clickTheLastLaneClick
 if(tool==='anchors'&&anchors?.first!=null)$('#notice').textContent=ui.firstLaneX+round(anchors.first)+ui.clickTheLastLaneCenter
 if(previous)saved.textContent=ui[previous]
 toast('')
 if(!d)return
 $('#kind').textContent=d.sim?ui.simulation:ui.localImage
 $('#status').textContent=themeName(d.style)+'    ·    '+visible(d).length+ui.lanes
 props()
 if(preset!=null&&$('#markerPreset'))$('#markerPreset').value=preset
 if(expanded!=null&&$('#props details'))$('#props details').open=expanded
 $('#props').scrollTop=scroll
 sheet.localize()
}
function match(){
 if(d.horizontal)return toast(ui.rotateLanesUprightBeforeMatching)
 const i=$('#markerPreset').value,p=markers()[i],l=current().l
 if(!p)throw Error(ui.selectOrAddALadder)
 if(l.direction===-1)return assistant(p)
 const ts=l.ticks.filter(t=>t.y>=d.crop[1]&&t.y<d.crop[3]).sort((a,b)=>a.y-b.y)
 if(ts.length!==p.bp.length||ts.some((t,i)=>t.bp&&+t.bp!==p.bp[i]))return assistant(p)
 confirmBox(ui.confirmMeasuredPositionsAndLadder,p.name+' · '+p.source+ui.fromTopToBottom+p.bp.join(ui.listSeparator)+ui.bpCheckAgainstVisibleBands,()=>change(()=>{ts.forEach((t,i)=>t.bp=p.bp[i]);acceptMarker(l);l.marker=p}),ui.confirmMatch)
}
function presets(){
 const ps=stored('labs',[])
 dialog(ui.experimentPresets,'<p>'+ui.reuseSampleNamesTemplatesPrimers+'</p><input id="presetName" placeholder="'+ui.newPresetName+'">'+btn('keep',ui.saveCurrentSettings)+
 (ps.length?'<select id="lab">'+opts(ps.map((p,i)=>[i,p.name]),0)+'</select><div class="pair">'+btn('discard',ui.removePreset)+btn('use',ui.applyPreset,'primary')+'</div>':''))
 const samples=visible(d).filter(l=>l.role!=='ladder')
 $('[data-do=keep]').onclick=()=>run(()=>{
   const name=$('#presetName').value.trim()
   if(!name)throw Error(ui.enterAPresetName)
   const pick=(obj,keys)=>Object.fromEntries(keys.map(k=>[k,obj[k]??'']))
   ps.push({name,rows:samples.map(l=>pick(l,fields.slice(1))),style:pick(d,['style','size','font','gap','bracket'])})
   saveLocal('labs',ps);presets()
 })
 if(ps.length){
  $('[data-do=discard]').onclick=()=>{ps.splice(+$('select#lab').value,1);saveLocal('labs',ps);presets()}
  $('[data-do=use]').onclick=()=>run(()=>{
    const p=ps[+$('#lab').value]
    if(p.rows.length!==samples.length)throw Error(ui.thisPresetHas+p.rows.length+ui.samplesCheckTheLaneCount)
    change(()=>{Object.assign(d,p.style);samples.forEach((l,i)=>Object.assign(l,p.rows[i]))});modal.close()
  })
 }
}
function save(blob,suffix){
 const a=document.createElement('a');a.download=(d.name||'Gel').replace(/[^\w\u4e00-\u9fff.-]+/g,'_')+suffix
 a.href=URL.createObjectURL(blob);a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function configOnly(){
 if(!d.reviewed||visible(d).some(l=>l.pendingMarker))throw Error(ui.confirmLaneAndMarkerPositions)
 validate(d)
 const {schema_version,data_kind,panels,appearance,export:exp}=project()
 panels[0].groups=panels[0].groups.filter(g=>g.lanes.length>1)
 if(d.horizontal||d.rotation%90||panels[0].lanes.filter(l=>l.role==='ladder').length>2)throw Error(ui.saveAFullStudioProject)
 if(asset.meta.exif_orientation!==1)throw Error(ui.theLegacyCliCannotRead)
 if(!panels[0].lanes.length)throw Error(ui.addALaneFirst)
 // The legacy renderer repeats the full "Expected ... bp" on every lane.
 // Reserve additional horizontal room and default to vector-only legacy output.
 const [a,b,c,f]=d.crop
 const w=Math.min(20,Math.max(8,panels[0].lanes.length*1.4))
 const layout={size_inches:[w,Math.min(36,3.4+w*(f-b)/(c-a))]}
 exp.formats=['svg']
 save(new Blob([JSON.stringify({schema_version,data_kind,panels,appearance,layout,export:exp},null,2)],{type:'application/json'}),'.annotation_config.json')
 modal.close()
}
function saveJSON(){
 validate(d)
 save(new Blob([JSON.stringify(project())],{type:'application/json'}),'.studio.json')
 dirty=false;$('#saved').textContent=ui.jsonDownloadRequested;toast(ui.projectPreparedWithOriginalImage)
}
function exportDialog(){
 dialog(ui.exportFigure,'<p>'+ui.projectJsonIncludesTheOriginal+'</p>'+
 (!d.reviewed?'<p class="warn">'+ui.reviewCandidateLanePositionsBefore+'</p>':'')+
 (visible(d).some(l=>l.pendingMarker)?'<p class="warn">'+ui.confirmEachMOrChange+'</p>':'')+
 (scene.warnings.length?'<p class="warn">'+scene.warnings.map(key=>ui[key]).join(' · ')+'</p>':'')+
 '<label>'+ui.pngResolution+'<select id="dpi">'+opts([600,300,150].map(x=>[x,x+' dpi']),d.dpi)+'</select></label>'+
 '<div class="pair">'+['PNG','SVG','PDF','JSON'].map(f=>btn('out:'+f,f+(f==='SVG'?ui.editable:f==='JSON'?ui.project:''),f==='SVG'?'primary':'outline')).join('')+'</div>'+btn('config',ui.configurationJsonLegacyCli)+'<p>'+ui.configurationFilesRequireTheOriginal+'</p><p id="progress"></p>')
}
async function output(fmt){
 if(fmt==='JSON'){saveJSON();modal.close();return}
 validate(d)
 if(visible(d).some(l=>l.pendingMarker))throw Error(ui.confirmEachMOrChangeAlt)
 if(!d.reviewed)throw Error(ui.confirmCandidatePositionsInProperties)
 if(!visible(d).length)throw Error(ui.noLanesInTheCurrent)
 if(scene.warnings.some(w=>w==='labelsAreTooCrowdedShorten'))throw Error(ui.labelsAreTooCrowdedShorten)
 d.dpi=+$('#dpi').value
 const t=performance.now()
 $('#progress').textContent=ui.exporting+fmt+'…'
 const el=$('#dialog')
 el.inert=true
 try{
   const r=await post('/export?format='+fmt.toLowerCase(),JSON.stringify(project()))
   save(await r.blob(),'.'+fmt.toLowerCase())
   modal.close();toast(fmt+ui.exportedIn+Math.round(performance.now()-t)+' ms')
 }finally{el.inert=false}
}
let space=false,renaming=[]
const actions={
 import:()=>{pending=null;$('#file').click()},open:()=>$('#project').click(),link:()=>{modal.close();$('#file').click()},
 new:()=>dialog(ui.newProject,'<p>'+ui.chooseAGelImageOr+'</p>'+btn('replace',ui.chooseGelImage,'primary')+btn('example',ui.openSimulation)),
 replace:()=>{modal.close();pending=null;$('#file').click()},example:()=>{modal.close();return example()},
 save:saveJSON,config:configOnly,export:exportDialog,detect,review:()=>change(()=>{d.reviewed=true;d.log.push('Candidate positions reviewed')}),
 close:()=>modal.close(),undo:()=>historyMove(undo,redo),redo:()=>historyMove(redo,undo),
 cw:()=>rotate((d.rotation+90)%360),ccw:()=>rotate((d.rotation+270)%360),
 reset:()=>d.rotation?rotate(0,true):cropTo(full(0)),uncrop:()=>cropTo(full(d.rotation)),
 crop:()=>setTool('crop'),edge:autoCrop,straighten,locate,library,merge,
 assistant:()=>assistant(),accept:()=>change(()=>acceptMarker(current().l)),
 width:()=>focusOn('width'),jump:()=>focusOn('jump'),enlarge:()=>focusOn('lane'),head:()=>focusOn('header'),
 table,presets,newMarker,useMarker:match,moreTick:()=>{selected='l'+current().l.id;setTool('marker');props()},removeBand:remove,
 resetStyles:()=>confirmBox(ui.resetAllStylesAlt,ui.removeObjectTypeGroupAnd,()=>change(()=>{
   for(const k of ['autoPalette','objectStyles','typeStyles','groupColors','figureColor'])delete d[k]
   for(const l of d.lanes){delete l.color;delete l.sampleColor}
   for(const n of d.notes)Object.assign(n,{size:12,color:'#FFFFFF'})
   Object.assign(d,{size:100,gap:3,bracket:3,font:'Arial'})
  }),ui.resetToDefault),
 delete:remove,format:()=>change(()=>Object.assign(d,{size:100,gap:3,bracket:3,font:'Arial'})),
 properties:()=>{tab='properties';props()},layers:()=>{tab='layers';props()},
 guides:()=>{guides=!guides;$('[data-do=guides]').classList.toggle('on',guides);draw()},
 minus:()=>magnify(.8),plus:()=>magnify(1.25),fit:()=>{dx=dy=0;zoom=1;fit()},
 help:()=>dialog(ui.quickStart,'<p>'+ui.dropAPngJpegOr+'</p><p>'+ui.selectOrDragLanesIn+'</p><p>'+ui.selectAMarkerLaneAnd+'</p><p>'+ui.confirmTheCandidatesSaveYour+'</p><p>'+ui.spaceDragToPanScroll+'</p>'+btn('close',ui.gotIt,'primary'))
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b||busy)return
 if(b.dataset.tool){setTool(b.dataset.tool);return}
 if(b.dataset.pick){pick(b.dataset.pick);return}
 if(b.dataset.color){
  const {l}=current()
  change(()=>{if(d.autoPalette)delete d.autoPalette['l:'+l.id];l.color=b.dataset.color})
  return
 }
 const act=b.dataset.do||''
 if(act.startsWith('del:')){selected=act.slice(4);remove();return}
 if(act.startsWith('out:')){run(()=>output(act.slice(4)));return}
 if(Object.hasOwn(actions,act))run(actions[act])
})
modal.onclose=()=>{if(scene)draw()}
function replaceFile(f){
 const p=pending;pending=null
 const act=()=>load(f,f.name,p)
 if(dirty)confirmBox(ui.switchProjects,ui.unsavedChangesInThisTab,act,ui.continue)
 else run(act)
}
$('#file').onchange=e=>{const f=e.target.files[0];if(f)replaceFile(f);e.target.value=''}
$('#project').onchange=e=>{
 const f=e.target.files[0];e.target.value=''
 if(!f)return
 const act=async()=>openProject(JSON.parse(await f.text()))
 if(dirty)confirmBox(ui.openProject,ui.youHaveUnsavedChanges,act,ui.continue)
 else run(act)
}
document.ondragover=e=>{e.preventDefault();$('#drop').hidden=false}
document.ondragleave=e=>{if(!e.relatedTarget)$('#drop').hidden=true}
document.ondrop=e=>{e.preventDefault();$('#drop').hidden=true;const f=e.dataTransfer.files[0];if(f&&!busy)replaceFile(f)}
document.onkeydown=e=>{
 if(busy||modal.open)return
 const cmd=e.ctrlKey||e.metaKey
 if(cmd&&e.key.toLowerCase()==='s'){e.preventDefault();return run(saveJSON)}
 if(e.target.closest('#dock,#palette'))return
 if(e.target.matches('input,select,textarea')){if(e.key==='Escape')e.target.blur();return}
 if(e.code==='Space'){space=true;e.preventDefault()}
 if(e.key==='Escape'){drag=null;setTool('select');pick('')}
 if(['Backspace','Delete'].includes(e.key)){
  e.preventDefault()
  if(chosen.length)change(()=>{for(const id of chosen)override(d,id,{hidden:true})})
  else remove()
 }
 if(cmd&&['z','y'].includes(e.key.toLowerCase())){e.preventDefault();run(e.shiftKey||e.key==='y'?actions.redo:actions.undo)}
}
document.onkeyup=e=>{if(e.code==='Space')space=false}
window.onblur=()=>{space=false}
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}}
try{
 if(sessionStorage.sfs&&sessionStorage.sfsOriginal){
  const p=JSON.parse(sessionStorage.sfs);p.original=sessionStorage.sfsOriginal
  await openProject(p);dirty=true;toast(ui.draftRestored)
 }else await example()
}catch(e){toast(ui.couldNotRestoreTheDraft+e.message);await example()}

let anchors
function locate(){
 dialog(ui.laneAlignment,'<p>'+ui.adjustOrientationAndCropFirst+'</p><label>'+ui.referenceLadderOptional+'<select id="prior">'+opts([['',ui.imageFeaturesOnly],...markers().map((p,i)=>[i,p.name])],'')+'</select></label>'+btn('autoL',ui.autoDetect)+
 '<label>'+ui.laneCountIncludingMarkersEmpty+'<input type="number" id="count" min="1" max="120" value="'+(visible(d).length||8)+'"></label>'+
 btn('byCount',ui.alignUsingCountAndSignal,'primary')+btn('anchorL',ui.twoAnchorsEquallySpacedWells))
 const count=()=>{
  const n=+$('#count').value
  if(!Number.isInteger(n)||n<1||n>120)throw Error(ui.enterALaneCountFrom)
  return n
 }
 $('[data-do=autoL]').onclick=()=>{modal.close();run(()=>detect(0,markers()[$('#prior').value]?.bp))}
 $('[data-do=byCount]').onclick=()=>run(()=>{const n=count();modal.close();return detect(n,markers()[$('#prior').value]?.bp)})
 $('[data-do=anchorL]').onclick=()=>run(()=>{
  const n=count()
  if(n<2)throw Error(ui.twoAnchorsRequireAtLeast)
  anchors={n};modal.close();setTool('anchors')
 })
}
function anchorClick(x){
 const {n,first}=anchors
 if(first==null){anchors.first=x;$('#notice').textContent=ui.firstLaneX+round(x)+ui.clickTheLastLaneCenter;return}
 const start=Math.min(first,x),step=Math.abs(x-first)/(n-1)
 if(step<2)return toast(ui.anchorsAreTooCloseSelect)
 setTool('select')
 confirmBox(ui.use+n+ui.evenlySpacedLaneCandidates,ui.spacing+round(step)+ui.pxThisReplacesLaneAnnotations,()=>change(()=>{
  d.axisBase=d.rotation;d.horizontal=false;d.lanes=Array.from({length:n},(_,i)=>lane(start+i*step,'L'+(i+1),step*.68))
  d.log.push('Equal wells '+[first,x,n]);selected='';d.reviewed=false
 }))
}
function merge(){
 if(d.horizontal)return toast(ui.rotateLanesUprightBeforeMerging)
 const l=current().l,others=visible(d).filter(v=>v!==l).sort((a,b)=>Math.abs(a.x-l.x)-Math.abs(b.x-l.x))
 if(!others.length)throw Error(ui.noAdjacentLane)
 const m=others[0]
 confirmBox(ui.mergeNearestCandidates,ui.keepDataFor+l.label+ui.removeAnnotationsFor+m.label+ui.andAverageTheCentersThe,()=>change(()=>{
  l.width+=Math.abs(m.x-l.x);l.x=(m.x+l.x)/2;d.lanes=d.lanes.filter(v=>v!==m);d.reviewed=false
 }))
}
function svgPoint(svg,e){
 return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())
}
async function suggestion(){
 if(d.suggestion&&'tilt' in d.suggestion)return d.suggestion
 lock(true)
 try{
  const r=await inspect(asset,d.rotation,d.crop)
  return {tilt:r.tilt,edges:r.edges}
 }finally{lock(false)}
}
async function straighten(){
 lock(true)
 try{
  const lanes=d.horizontal?[]:visible(d).filter(l=>l.role==='ladder')
  const results=await (await post('/alignment',JSON.stringify({original:asset.original,rotation:d.rotation,crop:d.crop,lanes}))).json()
  showAlignment({d,asset,results,dialog,btn,svgPoint,rotate,run})
 }finally{lock(false)}
}
async function autoCrop(){
 const {edges}=await suggestion()
 const [x,y,r,b]=d.crop,w=r-x,h=b-y
 dialog(ui.autoCropSuggestedBounds,'<div class="work"><svg id="trim" class="workspace" viewBox="0 0 '+w+' '+h+'"><image width="'+w+'" height="'+h+'" preserveAspectRatio="none"/><g/></svg><div class="stack"><p>'+ui.dragASideCornerOr+'</p><label>'+ui.margin+'<input id="margin" type="range" min="0" max="15" value="3"></label><p id="range"></p>'+btn('all',ui.keepCurrentArea)+btn('uncropNow',ui.restoreFullImage)+'<div class="pair">'+btn('close',ui.cancel)+btn('trimOK',ui.applyCrop,'primary')+'</div></div></div>',true)
 const svg=$('#trim'),g=$('#trim g')
 $('#trim image').setAttribute('href',$('#photo').getAttribute('href'))
 let box,drag
 const entire=[0,0,w,h]
 function paint(){
  const [a,c,f,t]=box,u=f-a,v=t-c
  $('#range').textContent=u+' × '+v+' px · '+box.join(', ')
  let html='<path fill="#09102599" fill-rule="evenodd" d="M0 0H'+w+'V'+h+'H0Z M'+a+' '+c+'h'+u+'v'+v+'h-'+u+'Z"/><rect data-grab="move" x="'+a+'" y="'+c+'" width="'+u+'" height="'+v+'" fill="transparent" stroke="#76fff0" vector-effect="non-scaling-stroke" style="cursor:move"/>'
  const rad=8/(svg.getScreenCTM()?.a||1)
  for(const [i,j] of [[0,1],[2,1],[2,3],[0,3]]){
   const key=i+''+j
   html+='<circle data-grab="'+key+'" cx="'+box[i]+'" cy="'+box[j]+'" r="'+rad+'" fill="#71f4ea" style="cursor:'+(i===j-1?'nwse':'nesw')+'-resize"/>'
  }
  for(let i=0;i<4;i++){
   const z=box[i],path=i%2?'M'+(a+rad)+' '+z+'H'+(f-rad):'M'+z+' '+(c+rad)+'V'+(t-rad)
   html+='<path data-grab="'+i+'" d="'+path+'" stroke="transparent" stroke-width="'+2*rad+'" style="cursor:'+(i%2?'ns':'ew')+'-resize"/>'
  }
  g.innerHTML=html
 }
 function propose(){
  const pad=+$('#margin').value/100
  box=entire.map((n,i)=>edges?.[i]==null?n:Math.round(clamp(edges[i]+(i<2?-1:1)*pad*(i%2?h:w),0,i%2?h:w)))
  for(const l of visible(d)){
   box[0]=Math.min(box[0],Math.max(0,Math.floor(l.x-x-l.width/2)))
   box[2]=Math.max(box[2],Math.min(w,Math.ceil(l.x-x+l.width/2)))
   for(const yy of [...l.bands,...l.ticks.map(t=>t.y)])if(yy>=y&&yy<b){
    box[1]=Math.min(box[1],Math.max(0,Math.floor(yy-y-h*pad)))
    box[3]=Math.max(box[3],Math.min(h,Math.ceil(yy-y+h*pad)))
   }
  }
  if(box[2]-box[0]<24||box[3]-box[1]<24)box=entire.slice()
  paint()
 }
 propose();$('#margin').oninput=propose
 svg.onpointerdown=e=>{
  const k=e.target.dataset.grab;if(!k)return
  drag={k,p:svgPoint(svg,e),base:box.slice()};svg.setPointerCapture(e.pointerId)
 }
 svg.onpointermove=e=>{
  if(!drag)return
  const {p,k,base}=drag,q=svgPoint(svg,e)
  const delta=[Math.round(q.x-p.x),Math.round(q.y-p.y)]
  box=base.map((v,i)=>{
   const j=i%2
   if(k==='move')return v+clamp(delta[j],-base[j],entire[j+2]-base[j+2])
   return k.includes(i)?clamp(v+delta[j],i<2?0:base[i-2]+24,i<2?base[i+2]-24:entire[i]):v
  })
  paint()
 }
 svg.onpointerup=svg.onpointercancel=()=>drag=null
 $('[data-do=all]').onclick=()=>{box=entire.slice();paint()}
 const apply=v=>{modal.close();run(()=>cropTo(v))}
 $('[data-do=uncropNow]').onclick=()=>apply(full(d.rotation))
 $('[data-do=trimOK]').onclick=()=>apply(box.map((n,i)=>n+(i%2?y:x)))
}


function acceptMarker(l){
 l.pendingMarker=false
 if(!l.label||l.label==='M?')l.label='M'
 d.log.push('Marker verified '+l.id)
}
function spec(raw){
 const p={}
 for(const key of ['name','maker','model','bright','source','note'])p[key]=String(raw[key]??'').trim()
 const list=Array.isArray(raw.bp)?raw.bp:String(raw.bp??'').trim().split(/[，,、\s]+/)
 if(!p.name||!p.source||!list.length||list.length>150||list.some(n=>!/^[1-9]\d*$/.test(n)||!Number.isSafeInteger(+n)))throw Error(ui.enterANameSourceAnd)
 p.bp=list.map(Number)
 if(p.bp.some((n,i)=>i&&n>=p.bp[i-1]))throw Error(ui.enterSizesInDescendingOrder)
 return p
}
function newMarker(i=-1,copy=false){
 const records=stored('markers',[]),record=records[i]||{}
 const labels=[ui.ladderName,ui.manufacturer,ui.catalogNumberOrModel,ui.bandSizesBp,ui.referenceBands,ui.source,ui.notes]
 const keys=['name','maker','model','bp','bright','source','note']
 dialog(i<0?ui.addDnaLadder:copy?ui.duplicateLadder:ui.editLadder,'<p>'+ui.requiredPasteSizesFromLargest+'</p><div class="stack">'+keys.map((k,j)=>{
  const v=esc(record[k]??'')+(copy&&!j?ui.copy:'')
  return '<label>'+labels[j]+(k==='bp'?'<textarea id="pre3">'+v+'</textarea>':'<input id="pre'+j+'" value="'+v+'">')+'</label>'
 }).join('')+'</div>'+btn('keep',ui.saveLadder,'primary'))
 $('[data-do=keep]').onclick=()=>run(()=>{
  const p=spec(Object.fromEntries(keys.map((k,j)=>[k,$('#pre'+j).value])))
  const at=i<0||copy?records.length:i
  records[at]=p;saveLocal('markers',records);modal.close();props()
  if($('#markerPreset'))$('#markerPreset').value=at+Number(d.sim)
  else library()
 })
}
function library(){
 const ps=stored('markers',[])
 dialog(ui.dnaLadderLibraryAlt,'<p>'+ui.laddersStoredInThisBrowser+'</p>'+
 ps.map((p,i)=>'<div class="row"><strong>'+esc(p.name)+' · '+p.bp.length+'</strong><span class="spacer"></span><button data-edit="'+i+'">'+ui.edit+'</button><button data-copy="'+i+'">'+ui.duplicate+'</button><button data-remove="'+i+'">'+ui.delete+'</button></div>').join('')+
 '<input type="file" hidden id="presetFile" accept=".json"><div class="flex">'+btn('readSpecs',ui.importJson)+btn('writeSpecs',ui.exportJson)+btn('newMarker',ui.add,'primary')+'</div>')
 $('#dialog').querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>newMarker(+b.dataset.edit))
 $('#dialog').querySelectorAll('[data-copy]').forEach(b=>b.onclick=()=>newMarker(+b.dataset.copy,true))
 $('#dialog').querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>confirmBox(ui.deleteThisLadder,ps[b.dataset.remove].name,()=>{
  ps.splice(+b.dataset.remove,1);saveLocal('markers',ps);props();library()
 }))
 $('[data-do=writeSpecs]').onclick=()=>save(new Blob([JSON.stringify({version:1,markers:ps},null,2)],{type:'application/json'}),'.markers.json')
 $('[data-do=readSpecs]').onclick=()=>$('#presetFile').click()
 $('#presetFile').onchange=e=>run(async()=>{
  const f=e.target.files[0];if(!f)return
  if(f.size>1024**2)throw Error(ui.ladderFileExceedsMb)
  const data=JSON.parse(await f.text()),list=Array.isArray(data)?data:data.markers
  if(!Array.isArray(list)||!list.length)throw Error(ui.noLaddersAvailable)
  const add=list.map(spec)
  confirmBox(ui.import+add.length+ui.ladders,ui.checkTheManufacturerSSpecifications,()=>{
   saveLocal('markers',[...ps,...add]);props();library()
  })
 })
}


function assistant(preset){
 if(d.horizontal)return toast(ui.rotateLanesUprightToRescan)
 const l=current().l,[left,top,right,bottom]=d.crop,h=bottom-top
 const ps=markers(),active=preset||ps[$('#markerPreset').value]||l.marker
 if(active&&!ps.includes(active))ps.push(active)
 const within=t=>(t.x??l.x)>=left&&(t.x??l.x)<right&&t.y>=top&&t.y<bottom
 const outside=l.ticks.filter(t=>!within(t))
 const prev=l.lastScan||{}, width=Math.min(l.width,right-left)
 const fullROI=[Math.max(left,Math.floor(l.x-width*.34)),top,Math.min(right,Math.floor(l.x+width*.34)+1),bottom]
 let box=prev.roi?.length===4&&prev.roi.every((v,i)=>Number.isInteger(v)&&v>=d.crop[i%2]&&v<=d.crop[i%2+2])&&prev.x===l.x?prev.roi.slice():fullROI.slice()
 let ticks=structuredClone(l.ticks.filter(within)),scan,grab,lastScan,request=0,resize,past=[],future=[],removed=[]
 const tools='<div class="row"><b>'+ui.detectionRoi+'</b>'+btn('suggestBox',ui.suggestRoi)+btn('resetBox',ui.resetToDefault)+
 '<select id="roiZoom">'+opts([1,2,4,8].map(n=>[n,n+'×']),1)+'</select></div>'
 dialog(ui.markerAssistant+esc(l.label),'<div class="work markerWork"><div class="stack">'+tools+
 '<div class="strip"><svg id="roi" viewBox="0 0 330 600"><clipPath id="laneClip"><rect x="4" width="102" height="600"/></clipPath><image clip-path="url(#laneClip)" id="stripImage" preserveAspectRatio="none"/><path id="curve" stroke="#b2a8ff" fill="none"/><g id="peaks"/><g id="ticks"/><g id="roiBox"/></svg></div>'+
 '<div class="row"><select id="trace">'+opts([['detected',ui.backgroundCorrectedSignal],['smooth',ui.smoothedIntensity],['raw',ui.meanRgb]],'detected')+'</select><label><input type="checkbox" id="showPeaks" checked>'+ui.peaks+'</label><label><input type="checkbox" id="rejected">'+ui.rejections+'</label></div>'+
 '<p id="roiInfo"></p><p>'+ui.dragEdgesToResizeOr+'</p></div>'+
 '<div class="stack matchBox"><div class="pair"><label>'+ui.dnaLadderAlt+'<select id="spec">'+opts([['',ui.enterBpManually],...ps.map((p,i)=>[i,p.name])],active?ps.indexOf(active):'')+'</select></label><label>'+ui.migrationDirection+'<select id="direction"><option value="1">'+ui.largerAtTop+'</option><option value="-1">'+ui.smallerAtTop+'</option></select></label></div>'+
 '<div class="pair"><select id="mode">'+opts([['conservative',ui.conservative],['balanced',ui.balanced],['sensitive',ui.sensitive]],prev.mode||'balanced')+'</select>'+btn('rescan',ui.rescanLane)+'</div>'+
 '<details id="advanced"><summary>'+ui.advancedSettings+'</summary><div class="params"><label>'+ui.sensitivity+'<input id="sensitivity" type="number" min=".2" max="5" step=".1" value="'+esc(prev.sensitivity||1)+'"></label><label>'+ui.minGapPx+'<input type="number" id="distance" min="1" max="10000" value="'+esc(prev.distance||Math.max(4,Math.round(width*.18),Math.round(h*.006)))+'"></label><label>'+ui.smoothingPxAuto+'<input type="number" id="smoothing" min="0" max="40" step=".1" value="'+esc(prev.smoothing||0)+'"></label></div>'+
 btn('usePeaks',ui.replaceVisibleTicksAndBp,'danger')+'</details><p id="scanStatus">'+ui.detecting+'</p><div id="rejectList" hidden></div>'+
 '<div id="choices"></div><div class="pair">'+btn('subset',ui.matchByOrder)+btn('infer',ui.matchByAnchors)+'</div>'+
 '<p>'+ui.selectVisibleSizesOrEnter+'</p>'+
 '<div class="row"><b>'+ui.draftTicks+'</b><span class="spacer"></span>'+btn('backPeak',ui.undo)+btn('nextPeak',ui.redo)+'</div>'+
 '<div class="tickrow"><b>'+ui.yPx+'</b><b>'+ui.bpAnchor+'</b><b>'+ui.proposed+'</b><b>'+ui.sourceAlt+'</b></div><div id="tickList"></div>'+
 '<p id="feedback" class="warn"></p><div class="flex">'+btn('takeAll',ui.selectAllSuggestions)+'<div class="spacer"></div>'+btn('close',ui.cancel)+btn('commit',ui.confirmLaneAndSelectedMatches,'primary')+'</div></div></div>',true)
 const svg=$('#roi'),list=$('#tickList'),specNow=()=>ps[$('#spec').value],direction=()=>+$('#direction').value
 const order=()=>ticks.sort((a,b)=>a.y-b.y)
 const yPos=t=>600*(t-top)/h
 const yValue=e=>clamp(round(top+svgPoint(svg,e).y*h/600),top,bottom-.1)
 function drawTicks(){
  $('#ticks').innerHTML=ticks.map((t,i)=>'<g data-index="'+i+'" transform="translate(0 '+yPos(t.y)+')"><path d="M 6 0 H 325" stroke="#6de0d0" stroke-dasharray="3 4" opacity=".6"/><circle cx="115" r="'+(5/Math.sqrt(+$('#roiZoom').value))+'" fill="'+(!t.auto?'#fff':t.confidence==='low'?'#ffcb78':'#61edda')+'"/><text x="274" y="3" font-size="'+(12/Math.sqrt(+$('#roiZoom').value))+'" fill="'+(t.guess?'#ffd578':'white')+'">'+esc(t.bp||t.guess||'?')+'</text></g>').join('')
 }
 function clear(){
  $('#feedback').textContent=''
  for(const t of ticks){delete t.guess;delete t.take}
  list.querySelectorAll('.proposed').forEach(el=>el.replaceChildren())
 }
 function render(){
  order();drawTicks()
  list.innerHTML=ticks.map((t,i)=>'<div class="tickrow"><input type="number" data-y="'+i+'" step=".1" value="'+round(t.y)+'"><input type="number" min="1" data-bp="'+i+'" placeholder="?" value="'+esc(t.bp)+'"><label class="proposed">'+(t.guess?'<input type="checkbox" data-take="'+i+'" '+(t.take?'checked':'')+'>'+t.guess:'')+'</label><span class="source '+(t.auto?t.confidence||'low':'verified')+'" title="'+esc(t.flags?.map(ladderHint).join(' · '))+'">'+(!t.auto?ui.manual:t.confidence==='high'?ui.high:ui.low)+(t.flags?.length?' ⚑':'')+'</span><button data-drop="'+i+'" title="'+ui.deletePosition+'">×</button></div>').join('')
 }
 function options(){
  clear()
  $('#choices').innerHTML=(specNow()?.bp||[]).map(n=>'<label><input type="checkbox" checked value="'+n+'">'+n+'</label>').join('')
  drawTicks()
 }
 $('#spec').onchange=options
 $('#direction').onchange=$('#choices').onchange=()=>{clear();drawTicks()}
 function snap(){return {...structuredClone({ticks,removed,box,lastScan}),scan}}
 function keep(){past.push(snap());if(past.length>20)past.shift();future=[]}
 function move(from,to){
  if(!from.length)return
  ++request;to.push(snap());({ticks,removed,box,lastScan,scan}=from.pop())
  $('[data-do=commit]').disabled=false
  if(scan){
   for(const k of ['mode','sensitivity','smoothing','distance'])$('#'+k).value=lastScan[k]
   paintScan()
  }
  render()
 }
 $('[data-do=backPeak]').onclick=()=>move(past,future)
 $('[data-do=nextPeak]').onclick=()=>move(future,past)
 list.onfocusin=e=>{if(e.target.type==='number')keep()}
 list.oninput=e=>{
  const a=e.target.dataset
  if(a.take!=null){ticks[a.take].take=e.target.checked;return}
  if(a.bp!=null){clear();ticks[a.bp].auto=false;ticks[a.bp].bp=e.target.value;drawTicks()}
 }
 list.onchange=e=>{
  const i=e.target.dataset.y
  if(i!=null){clear();ticks[i].auto=false;ticks[i].y=clamp(+e.target.value,top,bottom-.1);render()}
 }
 list.onclick=e=>{const i=e.target.dataset.drop;if(i!=null){keep();clear();removed.push(ticks[i].y);ticks.splice(+i,1);render()}}
 svg.onpointerdown=e=>{
  if(!scan||$('[data-do=commit]').disabled)return
  const handle=e.target.dataset.handle
  if(handle){
   keep();resize={handle,box:box.slice(),p:svgPoint(svg,e)}
   svg.setPointerCapture(e.pointerId);return
  }
  keep()
  const id=e.target.closest('[data-index]')?.dataset.index
  clear()
  if(id==null){
   const y=yValue(e)
   // Clicking an existing curve peak selects it instead of creating a duplicate.
   grab=ticks.find(t=>Math.abs(t.y-y)<Math.max(.5,h/600*3/svg.getScreenCTM().a))
   if(!grab){grab={y,bp:'',id:uid()};ticks.push(grab)}
   else list.children[ticks.indexOf(grab)]?.scrollIntoView({block:'nearest'})
  }
  else {grab=ticks[id];grab.auto=false}
  svg.setPointerCapture(e.pointerId);drawTicks()
 }
 svg.onpointermove=e=>{
  if(resize){
   const {handle,box:start,p}=resize,q=svgPoint(svg,e)
   const delta=[Math.round((q.x-p.x)/xscale),Math.round((q.y-p.y)*h/600)]
   box=start.map((v,i)=>{
    const j=i%2,lo=j?top:scan.bounds[0],hi=j?bottom:scan.bounds[2],min=j?8:2
    if(handle==='move')return v+clamp(delta[j],lo-start[j],hi-start[j+2])
    return +handle===i?clamp(v+delta[j],i<2?lo:start[i-2]+min,i<2?start[i+2]-min:hi):v
   })
   drawBox()
  }else if(grab){grab.auto=false;grab.y=yValue(e);drawTicks()}
 }
 svg.onpointerup=svg.onpointercancel=()=>{
  grab=null;render()
  if(resize){resize=null;run(()=>scanLane(false))}
 }
 $('#roiZoom').onchange=e=>{
  const strip=svg.parentElement,ratio=(strip.scrollTop+strip.clientHeight/2)/svg.clientHeight
  svg.style.height=(100*+e.target.value)+'%'
  strip.scrollTop=ratio*svg.clientHeight-strip.clientHeight/2
  strip.scrollLeft=Math.max(0,svg.clientWidth/6-strip.clientWidth/3);if(scan){drawBox();drawTicks()}
 }
 let xscale=1,stripX=0
 function drawBox(){
  const X=x=>stripX+(x-scan.bounds[0])*xscale
  const a=X(box[0]),b=yPos(box[1]),c=X(box[2]),d=yPos(box[3])
  const z=5/svg.getScreenCTM().a
  const edge=(id,x,y,w,h,cursor)=>'<rect data-handle="'+id+'" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="2" fill="#63f5d6" fill-opacity="'+(id==='move'?1:.2)+'" style="cursor:'+cursor+'"/>'
  $('#roiBox').innerHTML='<path fill="#0612269a" pointer-events="none" fill-rule="evenodd" d="M4 0H106V600H4Z M'+a+' '+b+'H'+c+'V'+d+'H'+a+'Z"/><rect x="'+a+'" y="'+b+'" width="'+(c-a)+'" height="'+(d-b)+'" stroke="#75f3d9" vector-effect="non-scaling-stroke" fill="none" pointer-events="none"/>'+
   edge(0,a-1.6*z,b,2*z,d-b,'ew-resize')+edge(2,c-.4*z,b,2*z,d-b,'ew-resize')+
   edge(1,5,Math.max(0,b-z),100,2*z,'ns-resize')+edge(3,5,Math.min(600-2*z,d-z),100,2*z,'ns-resize')+
   edge('move',(a+c)/2-12,Math.min(d-2*z,b+2.2*z),24,1.5*z,'move')
  $('#roiInfo').textContent=ui.centerX+round((box[0]+box[2])/2)+ui.width+(box[2]-box[0])+' px　Y '+box[1]+' – '+box[3]
 }
 function paintScan(){
  const img=$('#stripImage'),span=scan.bounds[2]-scan.bounds[0]
  xscale=Math.min(100/span,600/h);stripX=(110-span*xscale)/2
  for(const [k,v] of Object.entries({href:scan.preview,x:stripX,width:span*xscale,height:600}))img.setAttribute(k,v)
  const data=scan.curves[$('#trace').value]
  const a=Math.min(...data),b=Math.max(...data)
  const X=i=>130+132*(data[i]-a)/(b-a||1)
  $('#curve').setAttribute('d','M'+data.map((v,i)=>[X(i),yPos(scan.ys[i])]).join('L'))
  const dots=(items,rejected)=>items.map(p=>{
   const i=scan.ys.reduce((best,y,i)=>Math.abs(y-p.y)<Math.abs(scan.ys[best]-p.y)?i:best,0)
   return '<circle cx="'+X(i)+'" cy="'+yPos(p.y)+'" r="3" fill="'+(rejected?'#fb8a94':p.confidence==='high'?'#61edda':'#ffcb78')+'"><title>'+esc(ladderHint(p.reason)||p.flags.map(ladderHint).join(' · ')||ui.peaks)+'</title></circle>'
  }).join('')
  const rejected=$('#rejected').checked
  $('#peaks').innerHTML=($('#showPeaks').checked?dots(scan.peaks,false):'')+(rejected?dots(scan.filtered,true):'')
  $('#rejectList').hidden=!rejected
  $('#rejectList').textContent=scan.filtered.map(p=>'Y '+round(p.y)+' · '+ladderHint(p.reason)).join('　')||ui.noRejectedPeaks
  const flags=scan.peaks.filter(p=>p.flags.length)
  $('#scanStatus').textContent=scan.peaks.length+ui.peaksManualTicksRetained+(flags.length?'⚑ '+[...new Set(flags.flatMap(p=>p.flags.map(ladderHint)))].join(' / '):'')
  drawBox()
 }
 function mergeScan(replace=false){
  const tolerance=Math.max(2,lastScan.distance*.65)
  const manual=replace?[]:ticks.filter(t=>!t.auto||t.bp||t.verified)
  if(replace)removed=[]
  const fresh=scan.peaks.filter(p=>!manual.some(t=>Math.abs(p.y-t.y)<tolerance)&&!removed.some(y=>Math.abs(y-p.y)<tolerance))
  ticks=manual.concat(fresh.map(p=>({id:uid(),y:p.y,auto:true,bp:'',flags:p.flags,confidence:p.confidence})))
  clear();render()
 }
 async function scanLane(record=true){
  if(record&&scan)keep()
  const n=++request,status=$('#scanStatus')
  const o={rotation:d.rotation,crop:d.crop,x:l.x,width,roi:box.slice(),sensitivity:+$('#sensitivity').value,distance:+$('#distance').value,mode:$('#mode').value,smoothing:+$('#smoothing').value}
  status.textContent=ui.detecting
  const commit=$('[data-do=commit]')
  commit.disabled=true
  let result
  try{result=await (await post('/lane?options='+encodeURIComponent(JSON.stringify(o)),asset.blob)).json()}
  catch(e){if(n===request&&$('#roi')===svg){if(scan){box=scan.roi.slice();drawBox()}
    status.textContent=ui.detectionFailedExistingPeaksAre+e.message}return}
  finally{if(n===request)commit.disabled=false}
  if(n!==request||$('#roi')!==svg)return
  const first=!scan
  scan=result;lastScan=o;paintScan();mergeScan()
  if(first&&scan.peaks.length>=3){
   const a=scan.peaks[0].y,b=scan.peaks.at(-1).y
   if((b-a)<.4*h&&svg.parentElement.clientWidth>svg.clientWidth*2){
    $('#roiZoom').value='2';$('#roiZoom').onchange({target:$('#roiZoom')})
    svg.parentElement.scrollTop=((a+b)/2-top)/h*svg.clientHeight-svg.parentElement.clientHeight/2
   }
  }
 }
 $('#trace').onchange=$('#showPeaks').onchange=$('#rejected').onchange=()=>{if(scan)paintScan()}
 $('#mode').onchange=$('[data-do=rescan]').onclick=()=>run(()=>scanLane())
 const setBox=v=>{if(scan){keep();box=v.slice();run(()=>scanLane(false))}}
 $('[data-do=suggestBox]').onclick=()=>setBox(scan?.suggested)
 $('[data-do=resetBox]').onclick=()=>setBox(fullROI)
 $('[data-do=usePeaks]').onclick=()=>{
  if(!scan||!window.confirm(ui.replaceAllVisibleTicksIncluding))return
  keep();mergeScan(true)
 }
 function check(get){
  let previous
  for(const t of order()){
   const value=get(t)
   if(!value)continue
   if(!/^[1-9][0-9]*$/.test(value)||!Number.isSafeInteger(+value))throw Error(ui.enterAPositiveIntegerInAlt)
   if(previous&&(previous-value)*direction()<=0)throw Error(ui.checkTheDirectionAndSize)
   previous=+value
  }
 }
 function propose(byAnchor){
  clear();check(t=>t.bp)
  const values=Array.from($('#choices').querySelectorAll(':checked'),e=>+e.value).sort((a,b)=>(b-a)*direction())
  if(!values.length)throw Error(ui.selectALadderAndCheck)
  const refs=ticks.filter(t=>t.bp)
  if(refs.some(t=>!values.includes(+t.bp)))throw Error(ui.anAnchorIsMissingFrom)
  if(!byAnchor){
   if(values.length!==ticks.length)throw Error(ui.selectOneSizePerMeasured)
   if(ticks.some((t,i)=>t.bp&&+t.bp!==values[i]))throw Error(ui.conflictingKnownSizeCheckThe)
   ticks.forEach((t,i)=>{if(!t.bp)t.guess=values[i]})
  }else{
   if(refs.length<2)throw Error(ui.enterAtLeastTwoKnown)
   for(let i=1;i<refs.length;i++){
    const a=refs[i-1],b=refs[i]
    const spectrum=values.slice(values.indexOf(+a.bp),values.indexOf(+b.bp)+1).map(Math.log)
    const proposed=new Map()
    for(const t of ticks.filter(t=>!t.bp&&t.y>a.y&&t.y<b.y)){
     const estimate=spectrum[0]+(spectrum.at(-1)-spectrum[0])*(t.y-a.y)/(b.y-a.y)
     for(let j=1;j<spectrum.length-1;j++){
      const tolerance=.27*Math.min(Math.abs(spectrum[j]-spectrum[j-1]),Math.abs(spectrum[j+1]-spectrum[j]))
      if(Math.abs(estimate-spectrum[j])<=tolerance)proposed.set(j,proposed.has(j)?null:t)
     }
    }
    for(const [j,t] of proposed)if(t)t.guess=Math.round(Math.exp(spectrum[j]))
   }
  }
  render()
  $('#feedback').textContent=ticks.filter(t=>t.guess).length+ui.suggestionsCheckEachMatchOr
 }
 const local=fn=>()=>{try{fn()}catch(e){$('#feedback').textContent=e.message}}
 $('[data-do=takeAll]').onclick=()=>{
  const take=ticks.some(t=>t.guess&&!t.take)
  for(const t of ticks)if(t.guess)t.take=take
  render()
 }
 $('[data-do=subset]').onclick=local(()=>propose(false))
 $('[data-do=infer]').onclick=local(()=>propose(true))
 $('[data-do=commit]').onclick=local(()=>{
  const get=t=>t.take?t.guess:t.bp
  check(get)
  if(ticks.length+outside.length>150||ticks.some((t,i)=>i&&t.y===ticks[i-1].y))throw Error(ui.duplicatePositionsOrMoreThan)
  const next=ticks.map(t=>({id:t.id,y:t.y,...(t.x==null?{}:{x:t.x}),bp:get(t)?+get(t):'',auto:false,verified:true}))
  modal.close()
  change(()=>{
   if(lastScan)l.lastScan=lastScan
   l.direction=direction();l.ticks=outside.concat(next);l.marker=specNow()||null;acceptMarker(l);selected='l'+l.id
   d.log.push('ROI review '+l.id+' '+next.length+' positions')
  })
 })
 $('#direction').value=l.direction||1
 options();render();return scanLane(false)
}
