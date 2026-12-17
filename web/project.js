import {visible,clamp} from './layout.js'
export const uid=()=>crypto.randomUUID().slice(0,10)
export const lane=(x,label,width=70)=>({id:uid(),label,x,width,role:'sample',ticks:[],bands:[]})
export const fields=['id','label','template','primer','condition','replicate','expected_bp','group','color']

export const defaultStyle={style:'dark-premium',font:'Arial',size:100,bracket:3,gap:3}
export function blank(meta,filename){
 return {...defaultStyle,title:'PCR Product',name:filename.replace(/\.[^.]+$/,''),lanes:[],notes:[],sim:meta.simulated,
  crop:meta.crop_px,rotation:0,dpi:600,reviewed:true,log:[],marker:null}
}
export function candidates(d,result){
 const [x,y]=d.crop
 d.lanes=result.lanes.slice(0,120).map((c,i)=>{
  const marker=c.possible_marker
  const l=lane(c.oriented_x_px+x,marker?'M?':'L'+(i+1),c.oriented_span_px[1]-c.oriented_span_px[0])
  l.bands=c.bands.slice(0,150).map(b=>b.oriented_y_px+y)
  l.low=c.confidence==='low'
  if(marker){l.pendingMarker=true;l.score=c.ladder_score;l.role='ladder';l.ticks=l.bands.map((y,j)=>({id:uid(),y,bp:'',auto:true,confidence:c.bands[j].confidence}))}
  return l
 })
 d.reviewed=false
 d.suggestion={tilt:result.tilt,tiltScore:result.tilt_score,rotation:result.orientation,edges:result.edges,flags:result.flags,ms:result.ms}
 d.log.push('Candidate detection '+d.lanes.length+' lanes')
}
export function saveProject(d,asset,scene,version){
 const [x0,y0,x1,y1]=d.crop,ls=visible(d)
 const panel={id:'A',title:d.title,source:{path:asset.name,sha256:asset.meta.sha256},
  image:{rotate_clockwise:d.rotation,crop:d.crop},lanes:[],groups:[],ladder_ticks:[]}
 let previous=null
 for(const l of ls){
  const item={id:l.id,x:l.x,label:l.label||('L'+(panel.lanes.length+1)),role:l.role}
  for(const k of ['primer','condition','template','group','replicate'])if(l[k])item[k]=l[k]
  if(l.expected_bp&&l.role==='sample')item.expected_bp=Number(l.expected_bp)
  if(l.x>x0)item.span=[Math.max(x0,l.x-l.width/2),Math.min(x1,l.x+l.width/2)]
  panel.lanes.push(item)
  if(l.group){
    if(previous!==l.group)panel.groups.push({label:l.group,lanes:[],level:1})
    panel.groups.at(-1).lanes.push(l.id)
  }
  previous=l.group
  for(const b of l.ticks)if(b.y>=y0&&b.y<y1)panel.ladder_ticks.push({lane:l.id,y:b.y,...(b.bp?{bp:Number(b.bp)}:{label:'?'})})
 }
 const [w,h]=asset.meta.source_size_px,s=scene.scale
 return {schema_version:1,studio_version:version,data_kind:d.sim?'simulated':'experimental',
  panels:[panel],appearance:{style:d.style,font:d.font},export:{formats:['png','svg','pdf'],dpi:d.dpi},
  original:asset.original,editor:d,scene,
  processing:{source:asset.meta,origin:'EXIF-normalized, rotated, before crop. Top left pixel edges.',
    rotation_matrix:frame([w,h],d.rotation).matrix,
    original_angle:0,rotation_clockwise:d.rotation,center:[w/2,h/2],crop:[...d.crop],
    interpolation:d.rotation%90?'bicubic':'exact', 
    oriented_to_canvas_pt:[s,0,scene.image[0]-x0*s,0,s,scene.image[1]-y0*s],
    display:'Native, 16-bit rescaled to full-range 8-bit for display. No local edits.',log:d.log}}
}
export function restore(p,asset,settings){
 const a=p.panels?.[0]
 if(!a||p.panels.length!==1||a.well_rows||p.schema_version!==1)throw Error('仅支持单面板、单排的 schema 1 项目')
 if(a.source.sha256&&a.source.sha256!==asset.meta.sha256)throw Error('原图哈希与项目不一致')
 if(a.image?.levels||a.image?.display==='grayscale'||a.expected?.length||a.groups?.some(g=>g.level>1))throw Error('旧项目包含特殊显示、旧长度字段或多层括号，请用原 CLI 打开')
 const d=blank(asset.meta,asset.name)
 if(p.editor){
   if(Object.hasOwn(p.editor,'__proto__')||!['0.1.0','0.1.1',settings.version].includes(p.studio_version))throw Error('不支持此 Studio 版本')
   Object.assign(d,p.editor)
 }else{
   d.title=a.title||d.title
   d.rotation=a.image?.rotate_clockwise||0
   const f=frame(asset.meta.source_size_px,d.rotation),wh=[f.w,f.h]
   d.crop=a.image?.crop||[0,0,...wh]
   d.style=p.appearance?.style||d.style
   d.font=p.appearance?.font||d.font
   d.lanes=a.lanes.map(l=>{
     const id=String(l.id||l.label)
     const out={...lane(l.x,l.label,l.span?l.span[1]-l.span[0]:(wh[0]/(a.lanes.length+1)*.68)),...l,id}
     out.group=a.groups?.find(g=>g.lanes.includes(id))?.label||l.group||''
     out.ticks=(a.ladder_ticks||[]).filter(b=>b.lane===id).map(b=>({id:uid(),y:b.y,bp:b.bp||(/^\d+(?:\s*bp)?$/i.test(b.label)?parseInt(b.label):'')}))
     return out
   })
 }
 d.sim=asset.meta.simulated||p.data_kind==='simulated'||d.sim
 if(!['simulated','experimental'].includes(p.data_kind))throw Error('缺少项目数据类型')
 if(!Number.isFinite(d.size)||d.size<55||d.size>150||d.gap<0||d.gap>12||d.bracket<1||d.bracket>12)throw Error('无效排版参数')
 if(!Object.hasOwn(settings.styles,d.style)||!Array.isArray(d.lanes)||!Array.isArray(d.notes)||!Array.isArray(d.log)||
 !Number.isFinite(d.rotation)||Math.abs(d.rotation)>360||Math.abs(d.rotation*10-Math.round(d.rotation*10))>1e-6||!d.crop.every(Number.isInteger)||
 ![d.size,d.gap,d.bracket].every(Number.isFinite)||!['Arial','Helvetica','DejaVu Sans','Verdana','Times New Roman'].includes(d.font))throw Error('项目的样式或坐标不受支持')
 for(const l of d.lanes)if(l.role==='ladder'&&l.pendingMarker==null)l.pendingMarker=l.label==='M?'
 validate(d)
 return d
}
export function validate(d){
 if(d.lanes.length>120||d.notes.length>100)throw Error('标注数量超出单面板范围')
 if(Object.values(d.groupColors||{}).some(c=>!/^#[0-9a-f]{6}$/i.test(c)))throw Error('分组颜色无效')
 const ids=new Set()
 if(d.notes.some(n=>!Number.isFinite(n.x)||!Number.isFinite(n.y)||!Number.isFinite(n.size)||!/^#[0-9a-f]{6}$/i.test(n.color)))throw Error('文字参数无效')
 for(const l of d.lanes){
  if(typeof l.id!=='string'||!l.id||ids.has(l.id)||![l.width,l.x].every(Number.isFinite)||l.width<=0||!Array.isArray(l.ticks))throw Error('请检查泳道 ID 和位置，ID 不能重复')
  ids.add(l.id)
  if(l.color&&!/^#[0-9a-f]{6}$/i.test(l.color))throw Error('颜色请用 #RRGGBB')
  if(l.expected_bp&&!/^[1-9]\d*$/.test(l.expected_bp))throw Error('预期值请填正整数或留空')
  if(!['sample','ladder'].includes(l.role)||l.ticks.length>150)throw Error('请检查 Marker 数量')
  if(l.ticks.length){
    for(const b of l.ticks)if(!Number.isFinite(b.y)||(b.bp&&!/^[1-9]\d*$/.test(b.bp)))throw Error('请检查 Marker 位置与 bp 数值')
  }
 }
}
export const kinds=[['sample','Sample'],['ladder','Marker'],['nc','Negative Control (NC)'],['pc','Positive Control (PC)'],['blank','Blank']]
export const kindOf=l=>l.role==='ladder'?'ladder':l.kind||'sample'
export function changeKind(l,k){
 if(kindOf(l)===k)return
 if(k==='ladder'){
  l.sampleLabel=l.label;l.label='M';l.role='ladder';l.pendingMarker=false
  l.ticks=l.previousTicks||(l.bands||[]).map(y=>({id:uid(),y,bp:'',auto:true}))
  delete l.previousTicks
  l.sampleColor=l.color;l.color=''
 }else{
  if(l.role==='ladder'){
   l.previousTicks=l.ticks;l.ticks=[];l.label=l.sampleLabel||'';l.pendingMarker=false
   l.color=l.sampleColor||''
  }
  l.role='sample'
 }
 l.kind=k
}
export function appendRows(d,n){
 const ls=visible(d),end=d.crop[2],start=ls.at(-1)?.x??d.crop[0]
 if(n+d.lanes.length>120||end-start<n)throw Error('右侧空间不足或超过 120 道，请改用画布补道')
 const step=(end-start)/(n+1)
 for(let i=1;i<=n;i++)d.lanes.push(lane(start+i*step,'',Math.max(1,step*.68)))
 d.reviewed=false
}

// Same pixel-edge convention and expansion as gel_coordinates.rotation_frame.
export function frame([w,h],degrees){
 const a=degrees*Math.PI/180,c=+Math.cos(a).toFixed(14),s=+Math.sin(a).toFixed(14)
 const W=Math.ceil(Math.abs(w*c)+Math.abs(h*s)),H=Math.ceil(Math.abs(w*s)+Math.abs(h*c))
 return {w:W,h:H,matrix:[c,-s,(W-w*c+h*s)/2,s,c,(H-w*s-h*c)/2]}
}
