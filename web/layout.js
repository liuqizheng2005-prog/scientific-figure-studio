// Point coordinates. The same scene is drawn in the browser and replayed by Python.
import {objectId} from './objects.js'
export const clamp=(v,a,b)=>Math.min(b,Math.max(a,v))
const ctx=document.createElement('canvas').getContext('2d')
export const axis=d=>d.horizontal?'y':'x'
export const visible=d=>{
 const a=axis(d),i=+!!d.horizontal
 return d.lanes.filter(l=>l[a]>=d.crop[i]&&l[a]<d.crop[i+2]).sort((l,r)=>l[a]-r[a])
}
export function layout(d,t){
 const [x0,y0,x1,y1]=d.crop,ls=visible(d),items=[],hits=[],groups=[],colors=new Map(),objects=[]
 const horizontal=!!d.horizontal,warnings=new Set()
 const columns=[[],[]]
 for(const l of ls)if(l.role==='ladder'&&l.ticks.length)columns[+(l.x>=(x0+x1)/2)].push(l)
 columns[1].reverse()
 const size=d.size/100,head=t.type_pt.lane*size,meta=t.type_pt.metadata*size
 const pad=t.padding_pt+4
 function object(kind,id,key,defaults,ink){
  const oid=objectId(kind,id)
  const typeStyle={...defaults,...(d.figureColor?{fill:d.figureColor}:{}),...d.typeStyles?.[kind]}
  const style={...typeStyle,...(ink?{fill:ink}:{}),...d.objectStyles?.[oid]}
  const obj={id:oid,key,kind,style,typeStyle}
  objects.push(obj)
  return obj
 }
 const label=(kind,id,key,pt,fill,bold=false,ink,align='center')=>object(kind,id,key,
  {size:pt,fill,bold,italic:false,align,font:d.font,hidden:false},ink)
 const stroke=(kind,id,key,fill,ink)=>object(kind,id,key,
  {lw:t.line_pt,fill,hidden:false,dash:'solid',height:d.bracket,gap:kind==='guide'?3:4},ink)
 // Reserve label space outside the image. Never move individual bands.
 function measure(style,value){
  const {font,bold,italic,size}=style
  ctx.font=(italic?'italic ':'')+(bold?'bold ':'')+size+'px "'+font+'"'
  return ctx.measureText(String(value)).width
 }
 const heading=d.expectedTitle||'Expected'
 const expected=!horizontal&&ls.some(l=>l.role!=='ladder'&&l.expected_bp)
  ?label('expectedTitle','','expectedTitle',meta*.94,t.secondary,false,null,'right'):null
 const units=new Map()
 const tick=t.type_pt.tick*size
 const available=o=>o&&!o.style.hidden
 const fitWidth=(obj,value)=>available(obj)?Math.ceil(measure(obj.style,value)*1.12+6):0
 const sides=columns.map((col,side)=>col.map(l=>{
  const show=!horizontal&&l.ticks.some(b=>(b.x??l.x)>=x0&&(b.x??l.x)<x1&&b.y>=y0&&b.y<y1)
  if(!show)return 46
  const value=col.length>1?'#'+(ls.indexOf(l)+1)+' bp':'bp'
  const obj=label('unit',l.id,'unit:'+l.id,tick,t.text,true,null,side?'left':'right')
  units.set(l,{obj,value})
  return Math.max(46,fitWidth(obj,value)+8)
 }))
 const total=widths=>widths.reduce((a,b)=>a+b,0)
 const base=[46,columns[1].length?46:17]
 const gutter=[Math.max(46,total(sides[0]),fitWidth(expected,heading)+8),Math.max(base[1],total(sides[1]))]
 // Respect the core's page width limit. Scale only oversized label allocations.
 const budget=819-524,excess=gutter[0]+gutter[1]-base[0]-base[1]
 if(excess>budget){
  const room=Math.max(0,budget-columns.reduce((n,c)=>n+46*Math.max(0,c.length-1),0))
  const growth=gutter.map((w,i)=>w-Math.max(base[i],46*columns[i].length))
  const ratio=Math.min(1,room/Math.max(1,total(growth)))
  sides.forEach((widths,i)=>{
   gutter[i]-=growth[i]*(1-ratio)
   widths.forEach((width,k)=>widths[k]=46+(width-46)*ratio)
  })
 }
 const L=horizontal?200:gutter[0],R=horizontal?664:L+524-total(base)
 const W=horizontal?680:R+gutter[1]
 const scale=Math.min((R-L)/(x1-x0),1150/(y1-y0)),iw=(x1-x0)*scale,ih=(y1-y0)*scale
 const X=x=>L+(x-x0)*scale
 function text(role,obj,x,y,value,limit,cap=70){
  if(!value||obj.style.hidden)return
  const {font,bold=false,italic=false,fill,align,size}=obj.style
  const length=measure(obj.style,value)
  const actual=Math.max(1,Math.min(cap,size,size*Math.max(1,limit)/Math.max(1,length*1.04)))
  if(actual<4)warnings.add('labelsAreTooCrowdedShorten')
  if(actual+.2<size&&d.objectStyles?.[obj.id]?.size)warnings.add('someTextWasReducedTo')
  const width=Math.min(limit,length*actual/size)
  x=clamp(x+(align==='left'?-limit/2:align==='right'?limit/2:0),0,W)
  const item={role,key:obj.key,oid:obj.id,x,y,text:String(value),size:actual,fill,bold,italic,font,align}
  items.push(item)
  if(obj.key)hits.push({key:obj.key,oid:obj.id,x:x-(align==='left'?0:align==='right'?width:width/2)-1,
    y:y-actual*.6,w:Math.max(3,width+2),h:actual*1.2})
 }
 function line(role,obj,points,at){
  if(obj.style.hidden)return
  const {lw,dash,fill}=obj.style
  items.push({role,key:obj.key,oid:obj.id,points,fill,lw,dash})
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1])
  hits.push({key:obj.key,oid:obj.id,x:Math.min(...xs)-1.5,y:Math.min(...ys)-2,
   w:Math.max(...xs)-Math.min(...xs)+3,h:Math.max(...ys)-Math.min(...ys)+4,...at})
 }
 function bracket(obj,x,r,y,side=false){
  const h=obj.style.height,a=y+obj.style.gap
  const pts=[[x,a+h],[x,a],[r,a],[r,a+h]]
  line('brackets',obj,side?pts.map(([v,u])=>[u,v]):pts)
 }
 const extent=s=>s.hidden?0:s.gap+s.height+s.lw
 const palette=t.groups
 function groupInk(l){
  if(l.role==='ladder')return t.text
  const k=l.group||l.template
  if(!k||!palette.length)return t.text
  if(!colors.has(k))colors.set(k,palette[colors.size%palette.length])
  return colors.get(k)
 }
 const fields=['label','template','primer','condition','replicate','expected_bp']
 const content=(l,k)=>k==='label'?l.label||({nc:'NC',pc:'PC',blank:'Blank'}[l.kind]||''):
  l.role==='ladder'?'':k==='expected_bp'?(l[k]?l[k]+' bp':''):l[k]
 const title=label('title','','title',t.type_pt.title*size,t.text,true)
 const ty=pad+Math.max(4,title.style.hidden?0:title.style.size*.65)
 text('title',title,W/2,ty,d.title,d.sim?W-166:W-40)
 if(d.sim)text('title',{id:'simulation',key:'',style:{size:7,font:d.font,bold:true,align:'right',fill:t.secondary}},W-52,ty,'SIMULATED',70)
 const positions=ls.map((l,i)=>{
  const key='l'+l.id,ink=groupInk(l),explicit=l.role!=='ladder'&&l.group&&d.groupColors?.['g:'+l.group]
  const group=groups.at(-1)
  if(l.role!=='ladder'&&l.group){
   if(group&&group.name===l.group&&group.end===i-1)group.end=i
   else groups.push({name:l.group,start:i,end:i,
    title:label('group',l.group,'g'+l.id,meta*1.1,ink,true,explicit),
    bracket:stroke('groupBracket',l.group,'g'+l.id,ink,explicit)})
  }
  const header={}
  for(const k of fields)if(content(l,k)||k==='label'){
   header[k]=label(k,l.id,key,k==='label'?head:meta,k==='label'?ink:t.secondary,k==='label',l.color||explicit)
  }
  const a=axis(d),v=l[a],gap=Math.min(v-(ls[i-1]?.[a]??-Infinity),(ls[i+1]?.[a]??Infinity)-v)*scale
  const coord=horizontal?(v-y0)*scale:X(v)
  const edge=horizontal?Math.min(coord,ih-coord):Math.min(coord-L,L+iw-coord)
  return {coord,half:Math.max(0,Math.min(l.width*scale/2,.45*gap,edge)),space:Math.max(2,Math.min(gap,2*edge,iw*.5)-3),
   header,bracket:stroke('laneBracket',l.id,key,ink,l.color||explicit)}
 })
 const max=(rows,fn)=>Math.max(0,...rows.map(fn))
 const height=o=>!o||o.style.hidden?0:o.style.size*1.2
 const gh=max(groups,g=>height(g.title)),gb=max(groups,g=>extent(g.bracket.style))
 const top=ty+height(title)/2+7
 let cursor=top+(groups.length&&!horizontal?gh+gb+5:0)
 const rows={}
 for(const k of fields){
  let h=max(positions,p=>height(p.header[k]))
  if(h&&k==='expected_bp')h=Math.max(h,height(expected))
  if(h){rows[k]=cursor+h/2;cursor+=h+d.gap}
 }
 const by=cursor-d.gap
 const unitHeight=max([...units.values()],u=>height(u.obj))
 const T=horizontal?top+48:by+max(positions,p=>extent(p.bracket.style))+9+unitHeight,H=T+ih+pad
 const Y=y=>T+(y-y0)*scale
 if(expected&&rows.expected_bp)text('headers',expected,L/2,rows.expected_bp,heading,L-12)
 for(const g of groups){
  const a=positions[g.start],b=positions[g.end]
  const p=a.coord-a.half,q=b.coord+b.half
  if(horizontal){
   text('headers',g.title,33,T+(p+q)/2,g.name,58,q-p)
   bracket(g.bracket,T+p,T+q,62,true)
  }else{
   text('headers',g.title,(p+q)/2,top+gh/2,g.name,q-p)
   bracket(g.bracket,p,q,top+gh)
  }
 }
 ls.forEach((l,i)=>{
  const {coord,half,space,header,bracket:bar}=positions[i]
  const cx=horizontal?L:coord
  const block=Object.values(header).filter(o=>height(o)>0)
  const factor=Math.min(1,space/Math.max(1,block.reduce((s,o)=>s+height(o)+1,0)))
  let offset=T+coord-block.reduce((s,o)=>s+height(o)+1,0)*factor/2
  for(const o of block){
   const h=(height(o)+1)*factor
   const left=65+gb,right=L-5-extent(bar.style)
   text(l.role==='ladder'?'marker':'headers',o,horizontal?(left+right)/2:cx,
     horizontal?offset+h/2:rows[o.kind],content(l,o.kind),horizontal?right-left:space,horizontal?h*.8:70)
   offset+=h
  }
  if(horizontal)bracket(bar,T+coord-half,T+coord+half,L-4-extent(bar.style),true)
  else bracket(bar,cx-half,cx+half,by)
  if(l.role!=='ladder'||!l.ticks.length)return
  const left=cx<L+iw/2,dir=left?-1:1,col=columns[+!left],column=col.indexOf(l)
  const widths=sides[+!left],edge=(left?L:L+iw)+dir*total(widths.slice(0,column))
  const ticks=l.ticks.filter(b=>(b.x??l.x)>=x0&&(b.x??l.x)<x1&&b.y>=y0&&b.y<y1)
  const at=b=>horizontal?X(b.x??l.x):Y(b.y)
  ticks.sort((a,b)=>at(a)-at(b))
  if(!ticks.length)return
  if(!horizontal){
   const {obj,value}=units.get(l)
   text('marker',obj,edge+dir*widths[column]/2,T-7-unitHeight/2,value,widths[column]-12)
  }
  ticks.forEach((b,j)=>{
    const x=X(b.x??l.x),y=Y(b.y),k='b'+b.id
    const gap=Math.min(j?at(b)-at(ticks[j-1]):Infinity,j+1<ticks.length?at(ticks[j+1])-at(b):Infinity)
    const num=label('tick',b.id,k,tick,t.text,false,l.color,horizontal?'center':left?'right':'left')
    const guide=stroke('guide',b.id,k,t.guide,l.color)
    if(horizontal){
     const row=T-10-14*ls.slice(0,i).filter(v=>v.role==='ladder').length
     text('marker',num,x,row,b.bp||'?',Math.max(1,Math.min(34,gap-2)),10)
     line('guides',guide,[[x,row+6+guide.style.gap],[x,Math.max(row+6,y-half-2)]],{cx:x,cy:y})
    }else{
     const room=Math.min(32,Math.max(6,37-guide.style.gap))
     text('marker',num,edge+dir*(6+guide.style.gap+room/2),y,b.bp||'?',room,gap*.78)
     const end=left?Math.max(edge,x-half-2):Math.min(edge,x+half+2)
     line('guides',guide,[[edge+dir*6,y],[edge,y],[end,y]],{cx:x,cy:y})
    }
  })
 })
 for(const n of d.notes){
  if(n.x<x0||n.x>=x1||n.y<y0||n.y>=y1)continue
  const x=X(n.x),y=Y(n.y)
  text('notes',label('note',n.id,'n'+n.id,n.size,n.color,true,n.color),x,y,n.text,Math.min(x,W-x)*2-5)
 }
 return {w:W,h:H,image:[L,T,iw,ih],items,hits,objects,scale,background:t.canvas,warnings:[...warnings]}
}
