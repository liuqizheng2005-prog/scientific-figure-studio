// Point coordinates. The same scene is drawn in the browser and replayed by Python.
export const clamp=(v,a,b)=>Math.min(b,Math.max(a,v))
const ctx=document.createElement('canvas').getContext('2d')
export const visible=d=>d.lanes.filter(l=>l.x>=d.crop[0]&&l.x<d.crop[2]).sort((a,b)=>a.x-b.x)
export function layout(d,t){
 const [x0,y0,x1,y1]=d.crop,ls=visible(d),items=[],hits=[],groups=[],colors=new Map()
 const columns=[[],[]]
 for(const l of ls)if(l.role==='ladder'&&l.ticks.length)columns[+(l.x>=(x0+x1)/2)].push(l)
 columns[1].reverse()
 const extra=columns.map(c=>Math.max(0,c.length-1)*46)
 const W=524+extra[0]+extra[1],L=46+extra[0],R=W-extra[1]-(columns[1].length?46:17),scale=Math.min((R-L)/(x1-x0),1150/(y1-y0)),iw=(x1-x0)*scale,ih=(y1-y0)*scale
 const X=x=>L+(x-x0)*scale
 const size=d.size/100,head=t.type_pt.lane*size,meta=t.type_pt.metadata*size
 const text=(role,key,x,y,text,size,fill=t.text,bold=false,align='center',limit=500)=>{
  if(text===''||text==null)return
  text=String(text)
  ctx.font=(bold?'bold ':'')+size+'px "'+d.font+'"'
  const length=ctx.measureText(text).width
  const actual=Math.min(size,size*limit/Math.max(1,length*1.035))
  if(actual<4)warnings.add('标签过密，请缩短文字或分开相邻泳道')
  items.push({role,key,x,y,text,size:Math.max(1,actual),fill,bold,align})
 }
 const warnings=new Set()
 const line=(role,key,points,fill=t.guide,lw=t.line_pt)=>items.push({role,key,points,fill,lw})
 const bracket=(key,x,r,y,c)=>line('brackets',key,[[x,y+d.bracket],[x,y],[r,y],[r,y+d.bracket]],c)
 const palette=t.groups
 const groupInk=l=>{
   if(l.role==='ladder')return t.text
   const k=l.group||l.template
   const groupColor=d.groupColors?.['g:'+l.group]
   if(l.group&&groupColor)return groupColor
   if(!k||!palette.length)return t.text
   if(!colors.has(k))colors.set(k,palette[colors.size%palette.length])
   return colors.get(k)
 }
 const tint=l=>l.color||groupInk(l)
 const fields=[l=>l.label||({nc:'NC',pc:'PC',blank:'Blank'}[l.kind]||''),l=>l.template,l=>l.primer,l=>[l.condition,l.replicate].filter(Boolean).join(' · '),l=>l.role==='sample'&&l.expected_bp?l.expected_bp+' bp':'']
 const use=fields.filter((get,j)=>!j||ls.some(l=>get(l)))
 const title=t.type_pt.title*size,pad=t.padding_pt+4,ty=pad+title*.6
 text('title','title',W/2,ty,d.title,title,t.text,true,'center',d.sim?350:480)
 if(d.sim)text('title','',R,ty,'SIMULATED',7,t.secondary,true,'right')
 const gy=ty+title*.75+meta+6
 const positions=ls.map((l,i)=>{
  const cx=X(l.x),prev=i?cx-X(ls[i-1].x):Infinity,next=i+1<ls.length?X(ls[i+1].x)-cx:Infinity
  const half=Math.min(l.width*scale/2,.45*prev,.45*next,cx-L,L+iw-cx)
  const group=groups.at(-1)
  if(l.role!=='ladder' && l.group && group && group.label===l.group && group.end===i-1)group.end=i
  else if(l.role!=='ladder' && l.group)groups.push({label:l.group,start:i,end:i})
  return {cx,half,space:Math.min(prev,next,2*cx-6,2*(W-cx)-6,iw*.5)-4,c:tint(l)}
 })
 const ny=gy+(groups.length?meta*1.45+d.bracket+8:0)+head*.5
 const by=ny+Math.max(head*.58,meta*.55)+(use.length-1)*(meta+d.gap)+5
 const T=by+d.bracket+8,H=T+ih+pad
 if(use.includes(fields[4]))text('headers','',L-5,ny+(use.length-1)*(meta+d.gap),'Expected',meta*.94,t.secondary,false,'right',37)
 const Y=y=>T+(y-y0)*scale
 for(const g of groups){
  const a=positions[g.start],b=positions[g.end],key='g'+ls[g.start].id,ink=groupInk(ls[g.start])
  text('headers',key,(a.cx+b.cx)/2,gy,g.label,meta*1.1,ink,true,'center',b.cx-a.cx+a.half+b.half)
  bracket(key,a.cx-a.half,b.cx+b.half,gy+meta*.83,ink)
  hits.push({key,x:a.cx-a.half,y:gy-meta,w:b.cx-a.cx+a.half+b.half,h:2*meta+d.bracket})
 }
 ls.forEach((l,i)=>{
  const {cx,half,space,c}=positions[i], key='l'+l.id
  use.forEach((get,j)=>text(l.role==='ladder'?'marker':'headers',key,cx,ny+j*(meta+d.gap),get(l),j?meta:head,j&&!l.color&&!d.groupColors?.['g:'+l.group]?t.secondary:c,!j,'center',space))
  bracket(key,cx-half,cx+half,by,c)
  hits.push({key,x:cx-Math.max(5,space/2),y:ny-head*.72,w:Math.max(10,space),h:T-ny+head*.72})
  if(l.role!=='ladder'||!l.ticks.length)return
  const left=cx<L+iw/2,dir=left?-1:1,col=columns[+!left],edge=(left?L:L+iw)+dir*46*col.indexOf(l)
  const ticks=l.ticks.filter(b=>b.y>=y0&&b.y<y1).sort((a,b)=>a.y-b.y)
  if(!ticks.length)return
  let tick=t.type_pt.tick*size
  const align=left?'right':'left'
  text('marker',key,edge+dir*9,T-7,col.length>1?'#'+(i+1)+' bp':'bp',tick,t.text,true,align,28)
  const outer=left?i===0:i===ls.length-1
  const anchor=outer?cx+dir*(half+3):edge
  ticks.forEach((b,j)=>{
    const y=Y(b.y),k='b'+b.id
    const gap=Math.min(j?y-Y(ticks[j-1].y):Infinity,j+1<ticks.length?Y(ticks[j+1].y)-y:Infinity)
    const s=Math.max(1,Math.min(tick,gap*.8))
    if(s<4)warnings.add('Marker 标签过密，请核对相邻条带')
    text('marker',k,edge+dir*9,y,b.bp||'?',s,t.text,false,align,34)
    line('guides',k,[[edge+dir*6,y],[edge,y]])
    if(outer&&(anchor-edge)*dir<0)line('guides',k,[[edge,y],[anchor,y]],t.guide_on_gel)
    hits.push({key:k,x:left?edge-45:edge-1,y:y-Math.min(7,gap/2),w:46,h:Math.min(14,gap),cx,cy:y})
  })
 })
 d.notes.forEach(n=>{
   if(n.x<x0||n.x>=x1||n.y<y0||n.y>=y1)return
   const x=X(n.x),y=Y(n.y),key='n'+n.id
   text('notes',key,x,y,n.text,n.size,n.color,true,'center',Math.min(x,W-x)*2-5)
   hits.push({key,x:x-40,y:y-n.size*.7,w:80,h:n.size*1.4})
 })
 hits.push({key:'title',x:W*.15,y:ty-title*.7,w:W*.7,h:title*1.4})
 return {w:W,h:H,image:[L,T,iw,ih],items,hits,scale,background:t.canvas,warnings:[...warnings]}
}
