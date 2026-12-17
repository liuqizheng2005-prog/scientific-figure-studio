import {ui} from './i18n.js'
import {frame,mapPoint,inverse} from './project.js'
const $=s=>document.querySelector(s)
const round=n=>Math.round(n*10)/10
const sign=v=>(v>0?'+':'')+round(v)+'°'
const line=(points,color)=>'<polyline points="'+points.join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2" vector-effect="non-scaling-stroke"/>'
export function showAlignment({d,asset,results,dialog,btn,svgPoint,rotate,run}){
 const [w,h]=asset.meta.source_size_px,start=d.rotation
 const names={auto:ui.combinedReferences,marker:ui.markerCenterline,dual:ui.multipleMarkers,wells:ui.wellCenters,edge:ui.gelEdges,global:ui.overallOrientation}
 const {options,conflict}=results
 const source=inverse(frame([w,h],start).matrix)
 const toRaw=([x,y])=>mapPoint(source,[x+d.crop[0],y+d.crop[1]])
 const pane=id=>'<svg id="'+id+'" class="workspace"><image width="'+w+'" height="'+h+'" preserveAspectRatio="none"/><g class="grid"/><g class="refs"/><path class="ref" fill="none" stroke="#ffbc42" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>'
 dialog(ui.straightenKeepAnnotations,'<div class="work adjust"><div><div id="compareView"><div id="originalPane" hidden><b>'+ui.before+'</b>'+pane('originalTurn')+'</div><div><b id="newAngle"></b>'+pane('turn')+'</div></div>'+
 '<div class="row"><label><input id="compare" type="checkbox">'+ui.compare+'</label><label><input id="gridOn" type="checkbox" checked>'+ui.grid+'</label><label><input id="fitOn" type="checkbox" checked>'+ui.referenceLines+'</label></div></div>'+
 '<div class="stack"><label>'+ui.orientation+'<select id="quarter">'+[0,90,180,270].map(n=>'<option value="'+n+'">'+n+'°</option>').join('')+'</select></label>'+
 '<div class="row">'+ui.fineRotation+'<b id="fine"></b></div><input id="angle" type="range" min="-15" max="15" step=".1">'+
 '<label>'+ui.totalAnglePositiveClockwise+'<input type="number" id="deg" step=".1"></label>'+
 '<label>'+ui.reference+'<select id="basis">'+Object.entries(names).map(([k,name])=>'<option value="'+k+'" '+(!options[k]&&k!=='auto'?'disabled':'')+'>'+name+(options[k]?'　'+sign(options[k].angle):ui.insufficientEvidence)+'</option>').join('')+'</select></label>'+
 '<p id="evidence"></p>'+(conflict?'<p class="warn">'+ui.referencesDisagreeChooseAReliable+'</p>':'')+btn('tilt',ui.previewCorrection,'accent')+
 '<select id="turnMode"><option value="drag">'+ui.dragToRotate+'</option><option value="h">'+ui.levelTwoPoints+'</option><option value="v">'+ui.alignVertically+'</option></select>'+
 '<p>'+ui.clickTwiceOrDragA+'</p>'+btn('zero',ui.restoreOrientation)+
 '<div class="pair">'+btn('close',ui.cancel)+btn('turnOK',ui.applyRotation,'primary')+'</div></div></div>',true)
 const svg=$('#turn'),before=$('#originalTurn'),basis=$('#basis'),mode=$('#turnMode'),take=$('[data-do=tilt]')
 let angle=start,base=0,pivot,first,manual,record
 for(const el of [before,svg])el.querySelector('image').setAttribute('href',asset.preview)
 function paint(el,value){
  const f=frame([w,h],value),[a,b,c,e,g,i]=f.matrix
  el.setAttribute('viewBox','0 0 '+f.w+' '+f.h)
  el.querySelector('image').setAttribute('transform','matrix('+[a,e,b,g,c,i]+')')
  let grid=''
  if($('#gridOn').checked)for(let j=1;j<12;j++)grid+='M'+f.w*j/12+' 0V'+f.h+'M0 '+f.h*j/12+'H'+f.w
  el.querySelector('.grid').innerHTML='<path d="'+grid+'" stroke="#fff" opacity=".36" stroke-width="1" vector-effect="non-scaling-stroke"/>'
  const project=p=>mapPoint(f.matrix,p)
  const opt=options[basis.value],refs=manual?[manual]:(opt?.lines||[]).map(pair=>pair.map(toRaw))
  el.querySelector('.refs').innerHTML=$('#fitOn').checked?refs.map(pair=>line(pair.map(project),'#4fffee')).join(''):''
 }
 function set(v,write=true,slide=false){
  if(!Number.isFinite(v))return
  angle=round((v%360+360)%360)%360
  if(!slide)base=Math.round(angle/90)*90
  const fine=angle-base+360*Math.round((base-angle)/360)
  $('#quarter').value=base%360
  $('#angle').value=Math.min(15,Math.max(-15,fine))
  $('#fine').textContent=sign(fine)
  if(write)$('#deg').value=angle>315?round(angle-360):angle
  $('#newAngle').textContent=ui.preview+$('#deg').value+ui.change+sign(((angle-start+540)%360)-180)
  const opt=options[basis.value]
  $('#evidence').textContent=opt?(opt.sources||[basis.value]).map(k=>names[k]).join(ui.listSeparator)+' · '+({high:ui.highConfidence,medium:ui.mediumConfidence,low:ui.lowConfidenceAlt})[opt.level]+ui.correctionFromInitialAngle+sign(opt.angle):ui.insufficientEvidenceTryAligningTwo
  take.disabled=!opt||opt.level==='low'||round((start+opt.angle+360)%360)%360===angle
  paint(before,start);paint(svg,angle)
 }
 function input(v,write=true,slide=false){
  record=manual=first=null;svg.querySelector('.ref').removeAttribute('d');set(v,write,slide)
 }
 set(start)
 $('#quarter').onchange=e=>input(+e.target.value)
 $('#angle').oninput=e=>input(base+(+e.target.value),true,true)
 $('#deg').oninput=e=>{if(e.target.value)input(+e.target.value,false)}
 $('#deg').onchange=()=>set(angle)
 $('#compare').onchange=e=>$('#originalPane').hidden=!e.target.checked
 $('#gridOn').onchange=$('#fitOn').onchange=()=>set(angle)
 basis.onchange=()=>input(start)
 $('[data-do=zero]').onclick=()=>input(0)
 take.onclick=()=>{
  const opt=options[basis.value]
  input(start+opt.angle)
  const sources=opt.sources||[basis.value]
  const tracks=sources.includes('dual')?results.tracks:sources.includes('marker')?results.tracks.slice(0,1):[]
  record={basis:basis.value,sources,correction:opt.angle,level:opt.level,lines:opt.lines,crop:d.crop,
          tracks:tracks.map(({id,points})=>({id,points}))}
 }
 const polar=e=>{const r=svg.getBoundingClientRect();return Math.atan2(e.clientY-r.top-r.height/2,e.clientX-r.left-r.width/2)*180/Math.PI}
 mode.onchange=()=>input(angle)
 svg.onpointerdown=e=>{
  pivot={p:first||svgPoint(svg,e),offset:angle-polar(e)}
  svg.setPointerCapture(e.pointerId)
 }
 const showRef=(p,q)=>svg.querySelector('.ref').setAttribute('d','M'+p.x+' '+p.y+' L'+q.x+' '+q.y)
 svg.onpointermove=e=>{
  if(pivot&&mode.value==='drag')return input(polar(e)+pivot.offset)
  if(pivot||first)showRef(first||pivot.p,svgPoint(svg,e))
 }
 svg.onpointerup=e=>{
  if(!pivot)return
  const p=pivot.p,q=svgPoint(svg,e)
  pivot=null
  if(mode.value==='drag')return
  if(Math.hypot(p.x-q.x,p.y-q.y)<5){first=p;showRef(p,{x:p.x+4,y:p.y+4});return}
  first=null;svg.querySelector('.ref').removeAttribute('d')
  const a=Math.atan2(q.y-p.y,q.x-p.x)*180/Math.PI
  const back=inverse(frame([w,h],angle).matrix)
  manual=[p,q].map(t=>mapPoint(back,[t.x,t.y]))
  record={basis:mode.value,sourceLine:manual}
  set(angle+((mode.value==='v'?90:0)-a+450)%180-90)
 }
 svg.onpointercancel=()=>{pivot=first=null;svg.querySelector('.ref').removeAttribute('d')}
 $('[data-do=turnOK]').onclick=()=>{$('#modal').close();if(angle!==start)run(()=>rotate(angle,false,record))}
}
