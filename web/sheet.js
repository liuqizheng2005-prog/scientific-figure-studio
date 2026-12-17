import {ui,laneKind,matchesKind} from './i18n.js'
import {visible,clamp} from './layout.js'
import {objectId,override} from './objects.js'
import {appendRows,validate,kindOf,kinds,changeKind} from './project.js'
const $=s=>document.querySelector(s)
const base=[['kind','typeAlt',112],['label','sampleName',143],['template','template',115],['primer','primerPairAlt',126],['expected_bp','expectedBp',88],['group','group',120],['color','colorAlt',84]]
const extra=[['condition','experimentalConditions',122],['replicate','replicate',92]]
const palettes={
 'Studio Premium':['#E5C17A','#86B9AD','#8DBCE5','#C6A0D5','#E59A8C','#EEEEEE'],
 'Nature-inspired':['#4C78A8','#E07B67','#59A89C','#E3BA62','#9B88BC','#858585'],
 'Colorblind Friendly':['#0072B2','#E69F00','#009E73','#CC79A7','#56B4E9','#D55E00'],
 'Monochrome':['#EEEEEE','#D9D9D9','#C8C8C8','#B8B8B8','#AAAAAA','#999999']
}
function rgb(c){return c.slice(1).match(/../g).map(s=>parseInt(s,16))}
function luminance(c){
 return rgb(c).map(n=>n/255).map(n=>n<=.04045?n/12.92:((n+.055)/1.055)**2.4)
  .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0)
}
export function poorContrast(a,b){
 const light=luminance(a)+.05,dark=luminance(b)+.05
 return Math.max(light/dark,dark/light)<3
}
function adapt(c,bg){
 const target=luminance(bg)>.5?0:255
 if(target===0&&palettes.Monochrome.includes(c))return '#'+(255-rgb(c)[0]).toString(16).padStart(2,'0').repeat(3)
 for(let j=0;j<12&&poorContrast(c,bg);j++)
  c='#'+rgb(c).map(v=>Math.round(.88*v+.12*target).toString(16).padStart(2,'0')).join('')
 return c
}

export function createSheet(api){
 const {stored,saveLocal,get,esc,toast,preview,checkpoint,change,select,history,ink,theme}=api
 const dock=$('#dock'),wrap=$('#gridWrap'),grid=$('#sheet'),palette=$('#palette')
 const ls=()=>visible(get())
 let anchor=[0,1],end=[0,1],mode='cell',cols=base.slice(),drag,editor,choice,tracked
 const cell=(r,c)=>grid.tBodies[0]?.rows[r]?.cells[c+1]
 function range(){
  const [a,b]=anchor,[c,d]=end
  return [mode==='col'?0:Math.min(a,c),mode==='row'?0:Math.min(b,d),
   mode==='col'?ls().length-1:Math.max(a,c),mode==='row'?cols.length-1:Math.max(b,d)]
 }
 function targets(){const [a,,b]=range();return ls().slice(a,b+1)}
 function highlight(){
  const [r,c,b,z]=range()
  for(const node of grid.querySelectorAll('.chosen,.active'))node.classList.remove('chosen','active')
  for(let i=r;i<=b;i++){
   for(let j=c;j<=z;j++)cell(i,j)?.classList.add('chosen')
   cell(i,0)?.parentElement.firstElementChild.classList.add('chosen')
  }
  cell(...end)?.classList.add('active')
  $('#rangeInfo').textContent=ls().length?(b-r+1)+ui.rows+(z-c+1)+ui.columns:ui.noLanesYet
 }
 function set(r,c,extend=false,type='cell',scroll=false){
  if(!ls().length)return
  end=[clamp(r,0,ls().length-1),clamp(c,0,cols.length-1)]
  if(!extend)anchor=end.slice()
  mode=type;highlight()
  tracked=ls()[end[0]].id;select(tracked)
  if(scroll)reveal(cell(...end))
 }
 function reveal(el){
  if(!el)return
  const p=wrap.getBoundingClientRect(),q=el.getBoundingClientRect()
  if(q.top<p.top+32)wrap.scrollTop+=q.top-p.top-32
  if(q.bottom>p.bottom)wrap.scrollTop+=q.bottom-p.bottom
  if(q.left<p.left+45)wrap.scrollLeft+=q.left-p.left-45
  if(q.right>p.right)wrap.scrollLeft+=q.right-p.right
 }
 function value(l,k){
  if(k==='kind')return laneKind(kindOf(l))
  if(k==='color')return ink(l)
  return String(l[k]??'')
 }
 function sync(id,force=false){
  if(dock.hidden||editor)return
  const lanes=ls(),focus=lanes.findIndex(l=>l.id===id)
  const jump=focus>=0&&(force||tracked!==id||end[0]!==focus)
  if(jump){mode='row';end=[focus,1];anchor=end.slice();tracked=id}
  for(const pair of [end,anchor]){
   pair[0]=clamp(pair[0],0,Math.max(0,lanes.length-1))
   pair[1]=Math.min(pair[1],cols.length-1)
  }
  grid.innerHTML='<colgroup><col style="width:44px">'+cols.map(c=>'<col style="width:'+c[2]+'px">').join('')+'</colgroup>'+
   '<thead><tr><th>#</th>'+cols.map((c,j)=>'<th data-c="'+j+'">'+ui[c[1]]+'<span data-size="'+j+'"></span></th>').join('')+'</tr></thead>'+
   '<tbody>'+lanes.map((l,i)=>'<tr><th data-r="'+i+'">'+(i+1)+'</th>'+cols.map(([k],j)=>{
    const v=value(l,k)
    return '<td data-r="'+i+'" data-c="'+j+'" title="'+esc(v)+'">'+
     (k==='kind'?'<select aria-label="'+ui.laneType+'">'+kinds.map(([key,name])=>'<option value="'+key+'" '+(kindOf(l)===key?'selected':'')+'>'+laneKind(key)+'</option>').join('')+'</select>':
      k==='color'?'<button class="chip" style="background:'+esc(v)+'" title="'+ui.changeColor+'"></button>':esc(v))+'</td>'
   }).join('')+'</tr>').join('')+'</tbody>'
  highlight()
  if(jump)reveal(cell(focus,1))
 }
 function open(){
  dock.hidden=false;dock.classList.remove('collapsed');$('#fold').textContent=ui.laneTableAlt
  sync(api.currentId(),true)
 }
 $('#closeDock').onclick=()=>{dock.hidden=true;palette.hidden=true}
 $('#fold').onclick=()=>{
  const folded=dock.classList.toggle('collapsed')
  $('#fold').textContent=(folded?'▸':'▾')+ui.laneTableAltLabel
 }
 $('#extras').onchange=e=>{cols=base.concat(e.target.checked?extra:[]);sync()}
 $('#grip').onpointerdown=e=>{
  const y=e.clientY,h=dock.offsetHeight
  const bar=e.target;bar.setPointerCapture(e.pointerId)
  bar.onpointermove=t=>{dock.style.height=clamp(h+y-t.clientY,145,innerHeight*.53)+'px'}
  bar.onpointerup=bar.onpointercancel=()=>bar.onpointermove=null
 }
 function commit(fn){
  try{
   const next=structuredClone(get())
   fn(next)
   validate(next)
   change(()=>Object.assign(get(),next))
   wrap.focus({preventScroll:true})
   return true
  }catch(e){toast(e.message);return false}
 }
 function write(l,k,v){
  if(k==='kind'){
   if(!v)return
   const kind=kinds.find(([id,label])=>matchesKind(id,v))
   if(!kind)throw Error(ui.checkLaneTypesIfThe)
   changeKind(l,kind[0]);return
  }
  if(k==='expected_bp'&&v&&l.role==='ladder')throw Error(ui.enterMarkerSizesInThe)
  if(v.length>100)throw Error(ui.cellsAreLimitedToCharacters)
  l[k]=v
 }
 function batch(fn){
  const [a,c,b,z]=range()
  commit(d=>{
   const rows=visible(d)
   for(let i=a;i<=b&&rows[i];i++)for(let j=c;j<=z;j++)fn(rows[i],cols[j][0],rows,a,i)
  })
 }
 function empty(){batch((l,k)=>{if(k!=='kind')l[k]=''})}
 function fill(){batch((l,k,rows,a,i)=>{if(i>a&&k!=='kind')write(l,k,rows[a][k]??'')})}
 $('#fillDown').onclick=fill
 $('#copyAbove').onclick=()=>batch((l,k,rows,a,i)=>{
  if(i===a&&a&&l.role!=='ladder'&&rows[a-1].role!=='ladder')
   for(const key of ['template','primer','expected_bp','condition','replicate','group','color'])l[key]=rows[a-1][key]??''
 })
 $('#insertLane').onclick=()=>{
  if(commit(d=>appendRows(d,1)))set(ls().length-1,1,false,'row',true)
 }
 $('#removeRows').onclick=()=>{
  const ids=new Set(targets().map(v=>v.id))
  if(ids.size)api.confirm(ui.deleteAlt+ids.size+ui.laneAnnotations,ui.removeTextGroupsAndTicks,()=>{
   select('');commit(d=>d.lanes=d.lanes.filter(l=>!ids.has(l.id)))
  })
 }
 function edit(initial){
  const [i,j]=end,td=cell(i,j),l=ls()[i],key=cols[j][0]
  if(!td||editor)return
  if(key==='kind')return td.querySelector('select').focus()
  if(key==='color')return colors(td)
  const before=l[key],input=document.createElement('input')
  let saved=false
  editor=input;td.replaceChildren(input);input.maxLength=100;input.value=initial??before??''
  input.focus();if(initial==null)input.select()
  input.oninput=()=>{
   const v=input.value
   const bad=key==='expected_bp'&&v!==''&&(l.role==='ladder'||!/^[1-9][0-9]*$/.test(v))
   input.classList.toggle('invalid',bad)
   if(bad)return
   if(!saved){checkpoint();saved=true}
   l[key]=v;preview()
  }
  input.onblur=()=>{
   if(input.classList.contains('invalid'))toast(ui.invalidSizeTheLastValid)
   editor=null;td.title=td.textContent=value(l,key)
   if(key==='group'||key==='template'){
    for(const [r,row] of ls().entries()){
     const el=cell(r,6)
     if(el)el.title=el.firstChild.style.background=ink(row)
    }
   }
  }
  input.onkeydown=e=>{
   e.stopPropagation()
   if(!['Tab','Enter','Escape'].includes(e.key))return
   if(e.key==='Escape'){l[key]=before;preview()}
   e.preventDefault();input.blur();wrap.focus()
   if(e.key!=='Escape')step(e.key,e.shiftKey)
  }
  if(initial!=null)input.oninput()
 }
 function step(key,shift){
  const [r,c]=end
  const move={ArrowDown:[1,0],ArrowUp:[-1,0],ArrowLeft:[0,-1],ArrowRight:[0,1],Tab:[0,shift?-1:1],Enter:[shift?-1:1,0]}[key]
  set(r+move[0],c+move[1],shift&&key.startsWith('Arrow'),'cell',true)
 }
 grid.onpointerdown=e=>{
  if(e.button!==0||e.target===editor)return
  if(editor)editor.blur()
  const j=e.target.dataset.size
  if(j!=null){
   const widths=Array.from(grid.tHead.rows[0].cells,th=>th.getBoundingClientRect().width)
   const columns=grid.querySelectorAll('col')
   widths.forEach((v,i)=>{columns[i].style.width=v+'px';if(i)cols[i-1][2]=v})
   const el=e.target,x=e.clientX,w=widths[+j+1]
   el.setPointerCapture(e.pointerId)
   el.onpointermove=p=>{grid.querySelectorAll('col')[+j+1].style.width=(cols[j][2]=clamp(w+p.clientX-x,72,360))+'px'}
   el.onpointerup=el.onpointercancel=()=>el.onpointermove=null
   return
  }
  const td=e.target.closest('td,th');if(!td)return
  if(e.target.tagName!=='SELECT'){e.preventDefault();wrap.focus({preventScroll:true})}
  const {r,c}=td.dataset
  if(r==null&&c==null)return
  const type=r==null?'col':c==null?'row':'cell'
  if(e.target.closest('.chip')&&targets().length>1&&targets().includes(ls()[r]))return
  set(+(r||0),+(c||0),e.shiftKey,type)
  if(!e.target.matches('select,button'))drag={type}
 }
 document.addEventListener('pointermove',e=>{
  if(!drag)return
  const el=document.elementFromPoint(e.clientX,e.clientY)?.closest('#sheet td,#sheet th')
  if(!el)return
  const {r,c}=el.dataset
  if(r!=null&&c!=null&&(+r!==end[0]||+c!==end[1]))set(+r,+c,true,drag.type,true)
 })
 for(const key of ['pointerup','pointercancel','blur'])window.addEventListener(key,()=>drag=null)
 grid.onchange=e=>{if(e.target.matches('select')){const i=+e.target.parentElement.dataset.r;commit(d=>changeKind(visible(d)[i],e.target.value))}}
 grid.ondblclick=e=>{if(e.target.matches('td'))edit()}
 grid.onclick=e=>{if(e.target.matches('.chip'))colors(e.target)}
 wrap.onkeydown=e=>{
  if(e.target!==wrap)return
  const cmd=e.metaKey||e.ctrlKey,k=e.key.toLowerCase()
  if(cmd&&['d','z','y'].includes(k)){
   e.preventDefault();e.stopPropagation()
   if(k==='d')fill();else history(e.shiftKey||k==='y')
  }else if(!cmd&&!e.altKey){
   if(['Tab','Enter','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))step(e.key,e.shiftKey)
   else if(['Delete','Backspace'].includes(e.key))empty()
   else if(e.key==='F2'||e.key==='Process')edit()
   else if(e.key.length===1)edit(e.key)
   else return
   e.preventDefault();e.stopPropagation()
  }
 }
 function copy(e){
  if(e.target!==wrap)return
  const [,a,,b]=range()
  e.preventDefault();e.clipboardData.setData('text/plain',targets().map(l=>cols.slice(a,b+1).map(([k])=>value(l,k)).join('\t')).join('\n'))
  if(e.type==='cut')empty()
 }
 wrap.oncopy=wrap.oncut=copy
 wrap.onpaste=e=>{
  if(editor)return
  e.preventDefault()
  const rows=e.clipboardData.getData('text/plain').replace(/\r/g,'').replace(/\n$/,'').split('\n').map(s=>s.split('\t'))
  let [r,c,b,z]=range()
  if(/^(泳道序号|lane id|id|#)$/i.test(rows[0][0])){rows.shift();for(const row of rows)row.shift()}
  else if(/^(样品名|样品名称|sample name|lane type|type|类型)$/i.test(rows[0][0]))rows.shift()
  if(!rows.length)return
  if(!c&&!kinds.some(([k,v])=>matchesKind(k,rows[0][0])))c=1
  if(rows.length===1&&rows[0].length===1&&ls().length&&(r!==b||c!==z)){
   const v=rows[0][0].trim()
   batch((l,k)=>write(l,k,v));return
  }
  if(rows.some(row=>row.length+c>cols.length))return toast(ui.tooManyColumnsCheckThe)
  if(commit(d=>{
   if(r+rows.length>visible(d).length)appendRows(d,r+rows.length-visible(d).length)
   const all=visible(d)
   rows.forEach((row,i)=>row.forEach((v,j)=>write(all[r+i],cols[c+j][0],v.trim())))
  })){
   set(r,c);set(r+rows.length-1,c+rows[0].length-1,true)
  }
 }

 function colors(el){
  const lanes=targets()
  if(!lanes.length)return
  const bg=theme().canvas,first=lanes[0]
  const past=stored('customColors',[])
  const recent=Array.isArray(past)?past.filter(c=>/^#[0-9a-f]{6}$/i.test(c)).slice(0,6):[]
  const [,start,,stop]=range()
  const fields=cols.slice(start,stop+1).map(c=>c[0]).filter(k=>!['color','kind'].includes(k))
  const specific=mode!=='row'&&fields.length>0&&stop-start+1===fields.length
  const id=(l,k)=>objectId(k,k==='group'?l.group:l.id)
  choice??=luminance(bg)>.5?'Nature-inspired':'Studio Premium'
  const group=first.group&&first.role!=='ladder'
  palette.hidden=false
  palette.innerHTML='<div class="row"><strong>'+ui.annotationColors+'</strong><button id="leaveColor">✕</button></div><select id="scheme">'+Object.keys(palettes).map((k,i)=>'<option value="'+k+'">'+[ui.studioPalette,ui.naturePalette,ui.accessiblePalette,ui.grayPalette][i]+'</option>').join('')+'</select><div id="chips"></div>'+
   '<div class="row"><input id="customColor" aria-label="'+ui.customColor+'" type="color"><input id="hex" maxlength="7" aria-label="HEX"><button id="useHex">'+ui.set+'</button></div>'+
   (recent.length?'<div id="recentColors" title="'+ui.recentCustomColors+'">'+recent.map(c=>'<button data-value="'+c+'" style="background:'+c+'" title="'+c+'"></button>').join('')+'</div>':'')+
   '<select id="scope">'+(specific?'<option value="cell">'+ui.selectedTextOnly+'</option><option value="type">'+ui.sameField+'</option>':'')+'<option value="row">'+(lanes.length>1?ui.selected+lanes.length+ui.lanesAltLabel:ui.currentLane)+'</option><option value="group" '+(group?'':'disabled')+'>'+ui.entireGroup+esc(first.group||'')+'</option><option value="figure">'+ui.entireFigure+'</option></select>'+
   '<p id="contrast"></p><div class="pair"><button id="resetInk" class="outline">'+ui.resetToDefault+'</button><button id="allInk" class="accent">'+ui.applyPalette+'</button></div>'
  const scheme=$('#scheme'),hex=$('#hex'),native=$('#customColor'),chips=$('#chips')
  function display(c){
   hex.value=native.value=c
   $('#contrast').textContent=poorContrast(c,bg)?ui.lowBackgroundContrastTryAnother:ui.applyPaletteColorsByGroup
  }
  function show(){
   choice=scheme.value
   chips.innerHTML=palettes[choice].map(c=>choice==='Monochrome'?adapt(c,bg):c).map(c=>'<button title="'+c+'" style="background:'+c+'" data-ink="'+c+'"></button>').join('')
  }
  scheme.value=choice;show();scheme.onchange=show;display(specific?get().objectStyles?.[id(first,fields[0])]?.fill||ink(first):ink(first))
  function paint(c,all=false){
   if(c&&!/^#[a-f0-9]{6}$/i.test(c))return toast(ui.enterRrggbb)
   const scope=$('#scope').value,groupMode=scope==='group'
   const scale=palettes[choice].map(v=>adapt(v,bg))
   palette.hidden=true
   change(()=>{
    const d=get()
    d.groupColors??={}
    if(all){
     d.autoPalette={}
     const groups=new Map()
     for(const l of visible(d)){
      if(l.role==='ladder')continue
      const k=l.group||l.template||l.id
      if(!groups.has(k))groups.set(k,scale[groups.size%scale.length])
      if(l.group){d.groupColors['g:'+l.group]=groups.get(k);l.color=''}
      else l.color=groups.get(k)
      d.autoPalette[l.group?'g:'+l.group:'l:'+l.id]=groups.get(k)
     }
    }else if(scope==='cell'||scope==='type'){
     for(const l of lanes)for(const k of fields){
      if(k==='group'&&!l.group)continue
      override(d,id(l,k),{fill:c||null},scope==='type')
     }
    }else if(scope==='figure'){
     d.figureColor=c
    }else if(groupMode){
     const k='g:'+first.group
     if(d.autoPalette)delete d.autoPalette[k]
     if(c)d.groupColors[k]=c;else delete d.groupColors[k]
     for(const l of d.lanes)if(l.group===first.group&&l.role!=='ladder')l.color=''
    }else for(const l of lanes){
     if(d.autoPalette)delete d.autoPalette['l:'+l.id]
     l.color=c
    }
   })
   if(c&&poorContrast(c,bg))toast(ui.lowTextContrastTryAnother)
   wrap.focus({preventScroll:true})
  }
  function custom(c){
   if(/^#[a-f0-9]{6}$/i.test(c))try{saveLocal('customColors',[c,...recent.filter(v=>v!==c)].slice(0,6))}catch{}
   paint(c)
  }
  if(recent.length)$('#recentColors').onclick=e=>{if(e.target.dataset.value)paint(e.target.dataset.value)}
  $('#useHex').onclick=()=>custom(hex.value)
  hex.onkeydown=e=>{if(e.key==='Enter')custom(hex.value)}
  native.oninput=()=>display(native.value);native.onchange=()=>custom(native.value)
  chips.onclick=e=>{if(e.target.dataset.ink)paint(e.target.dataset.ink)}
  $('#allInk').onclick=()=>paint('',true)
  $('#resetInk').onclick=()=>paint('')
  $('#leaveColor').onclick=()=>palette.hidden=true
  const rect=el.getBoundingClientRect()
  palette.style.left=clamp(rect.left,8,innerWidth-palette.offsetWidth-12)+'px'
  palette.style.top=clamp(rect.top-palette.offsetHeight-6,8,innerHeight-palette.offsetHeight-10)+'px'
 }
 $('#paint').onclick=e=>colors(e.target)
 document.addEventListener('pointerdown',e=>{
  if(!palette.contains(e.target))palette.hidden=true
  if(editor&&editor!==e.target)editor.blur()
 },true)
 palette.onkeydown=e=>{e.stopPropagation();if(e.key==='Escape')palette.hidden=true}
 function restyle(bg){
  // Remap only preset colors when the user changes the canvas theme.
  const before=theme().canvas
  const map=new Map(Object.values(palettes).flat().map(c=>[adapt(c,before),adapt(c,bg)]))
  let warn=false
  const auto=get().autoPalette||{}
  const adjust=(k,c)=>{
   const next=auto[k]===c?(auto[k]=map.get(c)||c):c
   if(next&&poorContrast(next,bg))warn=true
   return next
  }
  for(const l of get().lanes)if(l.color)l.color=adjust('l:'+l.id,l.color)
  const groups=get().groupColors||{}
  for(const k in groups)groups[k]=adjust(k,groups[k])
  choice=null
  if(warn)toast(ui.someCustomColorsHaveLow)
 }
 function localize(){
  $('#fold').textContent=(dock.classList.contains('collapsed')?'▸':'▾')+ui.laneTableAltLabel
  palette.hidden=true
  const x=wrap.scrollLeft,y=wrap.scrollTop
  sync()
  wrap.scrollLeft=x;wrap.scrollTop=y
 }
 return {open,sync,restyle,localize}
}
