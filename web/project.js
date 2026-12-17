import {ui} from './i18n.js'
import {validateStyles} from './objects.js'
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
 d.axisBase=d.rotation;d.horizontal=false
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
  for(const b of l.ticks)if((b.x??l.x)>=x0&&(b.x??l.x)<x1&&b.y>=y0&&b.y<y1)panel.ladder_ticks.push({lane:l.id,y:b.y,...(b.bp?{bp:Number(b.bp)}:{label:'?'})})
 }
 const [w,h]=asset.meta.source_size_px,s=scene.scale
 return {schema_version:1,studio_version:version,data_kind:d.sim?'simulated':'experimental',
  panels:[panel],appearance:{style:d.style,font:d.font},export:{formats:['png','svg','pdf'],dpi:d.dpi},
  original:asset.original,editor:d,scene:{w:scene.w,h:scene.h,image:scene.image,items:scene.items,background:scene.background,scale:scene.scale},
  processing:{source:asset.meta,origin:'EXIF-normalized, rotated, before crop. Top left pixel edges.',
    rotation_matrix:frame([w,h],d.rotation).matrix,
    original_angle:0,rotation_clockwise:d.rotation,center:[w/2,h/2],crop:[...d.crop],
    interpolation:d.rotation%90?'bicubic':'exact', 
    oriented_to_canvas_pt:[s,0,scene.image[0]-x0*s,0,s,scene.image[1]-y0*s],
    display:'Native, 16-bit rescaled to full-range 8-bit for display. No local edits.',log:d.log}}
}
export function restore(p,asset,settings){
 const a=p.panels?.[0]
 if(!a||p.panels.length!==1||a.well_rows||p.schema_version!==1)throw Error(ui.onlySinglePanelSingleRow)
 if(a.source.sha256&&a.source.sha256!==asset.meta.sha256)throw Error(ui.imageChecksumDoesNotMatch)
 if(a.image?.levels||a.image?.display==='grayscale'||a.expected?.length||a.groups?.some(g=>g.level>1))throw Error(ui.useTheLegacyCliFor)
 const d=blank(asset.meta,asset.name)
 if(p.editor){
   if(Object.hasOwn(p.editor,'__proto__')||!['0.1.0','0.1.1','0.1.2','0.1.3',settings.version].includes(p.studio_version))throw Error(ui.unsupportedStudioVersion)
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
 if(!['simulated','experimental'].includes(p.data_kind))throw Error(ui.missingProjectDataType)
 if(!Number.isFinite(d.size)||d.size<55||d.size>150||d.gap<0||d.gap>12||d.bracket<1||d.bracket>12)throw Error(ui.invalidLayoutSettings)
 if(!Object.hasOwn(settings.styles,d.style)||!Array.isArray(d.lanes)||!Array.isArray(d.notes)||!Array.isArray(d.log)||
 !Number.isFinite(d.rotation)||Math.abs(d.rotation)>360||Math.abs(d.rotation*10-Math.round(d.rotation*10))>1e-6||!d.crop.every(Number.isInteger)||
 ![d.size,d.gap,d.bracket].every(Number.isFinite)||!['Arial','Helvetica','DejaVu Sans','Verdana','Times New Roman'].includes(d.font))throw Error(ui.unsupportedStyleOrCoordinates)
 for(const l of d.lanes)if(l.role==='ladder'&&l.pendingMarker==null)l.pendingMarker=l.label==='M?'
 validate(d)
 return d
}
export function validate(d){
 if(d.expectedTitle!=null&&(typeof d.expectedTitle!=='string'||d.expectedTitle.length>100||/[\r\n]/.test(d.expectedTitle)))throw Error(ui.badHeading)
 validateStyles(d)
 if(d.lanes.length>120||d.notes.length>100)throw Error(ui.tooManyAnnotationsForA)
 if(Object.values(d.groupColors||{}).some(c=>!/^#[0-9a-f]{6}$/i.test(c)))throw Error(ui.invalidGroupColor)
 const ids=new Set()
 if(d.notes.some(n=>!Number.isFinite(n.x)||!Number.isFinite(n.y)||!Number.isFinite(n.size)||!/^#[0-9a-f]{6}$/i.test(n.color)))throw Error(ui.invalidTextProperties)
 for(const l of d.lanes){
  if((l.y!=null&&!Number.isFinite(l.y))||typeof l.id!=='string'||!l.id||ids.has(l.id)||![l.width,l.x].every(Number.isFinite)||l.width<=0||!Array.isArray(l.ticks))throw Error(ui.checkLaneIdsAndPositions)
  ids.add(l.id)
  if(l.color&&!/^#[0-9a-f]{6}$/i.test(l.color))throw Error(ui.useRrggbbForColors)
  if(l.expected_bp&&!/^[1-9]\d*$/.test(l.expected_bp))throw Error(ui.enterAPositiveIntegerOr)
  if(!['sample','ladder'].includes(l.role)||l.ticks.length>150)throw Error(ui.checkTheMarkerTickCount)
  if(l.ticks.length){
    for(const b of l.ticks)if((b.x!=null&&!Number.isFinite(b.x))||!Number.isFinite(b.y)||(b.bp&&!/^[1-9]\d*$/.test(b.bp)))throw Error(ui.checkMarkerPositionsAndSizes)
  }
 }
}
export const kinds=[['sample','Sample'],['ladder','Marker'],['nc','Negative Control (NC)'],['pc','Positive Control (PC)'],['blank','Blank']]
export const kindOf=l=>l.role==='ladder'?'ladder':l.kind||'sample'
export function changeKind(l,k){
 if(kindOf(l)===k)return
 if(k==='ladder'){
  l.sampleLabel=l.label;l.label='M';l.role='ladder';l.pendingMarker=false
  l.ticks=l.previousTicks||(l.bands||[]).map((y,i)=>({id:uid(),y,x:l.bandPoints?.[i]?.[0]??l.x,bp:'',auto:true}))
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
 if(d.horizontal)throw Error(ui.rotateLanesUprightBeforeAdding)
 const ls=visible(d),end=d.crop[2],start=ls.at(-1)?.x??d.crop[0]
 if(n+d.lanes.length>120||end-start<n)throw Error(ui.insufficientSpaceOnTheRight)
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

// Anchors use pixel edges in the expanded, oriented image (before crop).
// Pass through original space so repeated changes never round or resample anchors.
export const mapPoint=([a,b,c,e,g,i],[x,y])=>[a*x+b*y+c,e*x+g*y+i]
export function inverse([a,b,c,e,g,i]){
 const det=a*g-b*e
 return [g/det,-b/det,(b*i-g*c)/det,-e/det,a/det,(e*c-a*i)/det]
}
const corners=([a,b,c,f])=>[[a,b],[c,b],[c,f],[a,f]]
function bounds(pts,w,h){
 const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1])
 return [Math.max(0,Math.floor(Math.min(...xs)+1e-7)),Math.max(0,Math.floor(Math.min(...ys)+1e-7)),
  Math.min(w,Math.ceil(Math.max(...xs)-1e-7)),Math.min(h,Math.ceil(Math.max(...ys)-1e-7))]
}
export function transformed(state,size,rotation,reset=false,reference=null){
 const d=structuredClone(state),before=frame(size,d.rotation),after=frame(size,rotation)
 const back=inverse(before.matrix),raw=p=>mapPoint(back,p),project=p=>mapPoint(after.matrix,p)
 const move=p=>project(raw(p)).map(v=>Math.round(v*1e9)/1e9)
 const mid=(d.crop[1]+d.crop[3])/2
 if(!d.cropSource&&String(d.crop)!==String([0,0,before.w,before.h]))d.cropSource=corners(d.crop).map(raw)
 if(reset)delete d.cropSource
 d.crop=d.cropSource?bounds(d.cropSource.map(project),after.w,after.h):[0,0,after.w,after.h]
 function anchor(item,x,y){
  const pt=item.sourcePoint
  const projected=pt&&projectBack(pt)
  if(!projected||Math.hypot(projected[0]-x,projected[1]-y)>1e-6)item.sourcePoint=raw([x,y])
  ;[item.x,item.y]=project(item.sourcePoint).map(v=>Math.round(v*1e9)/1e9)
 }
 const projectBack=p=>mapPoint(before.matrix,p)
 if(d.lanes.length)d.axisBase??=d.rotation
 const direction=angle=>{
  const a=(angle-d.axisBase)*Math.PI/180
  return Math.sign(Math.abs(Math.sin(a))>Math.SQRT1_2?-Math.sin(a):Math.cos(a))
 }
 const flipped=direction(d.rotation)!==direction(rotation)
 d.horizontal=d.lanes.length>0&&Math.abs(Math.sin((rotation-d.axisBase)*Math.PI/180))>Math.SQRT1_2
 for(const l of d.lanes){
  const x=l.x
  if(flipped&&(l.role==='ladder'||l.previousTicks))l.direction=-(l.direction||1)
  // Only supply missing X from measured inliers at the user's exact Y.
  const points=reference?.tracks?.find(m=>m.id===l.id)?.points||[]
  for(const t of [...l.ticks,...(l.previousTicks||[])]){
   const match=points.find(p=>Math.abs(p[1]+reference.crop[1]-t.y)<1e-5)
   anchor(t,t.x??(match?match[0]+reference.crop[0]:x),t.y)
  }
  l.bandPoints=(l.bandPoints||l.bands.map(y=>[x,y])).map(move)
  l.bands=l.bandPoints.map(p=>p[1])
  anchor(l,x,l.y??mid)
  const scan=l.lastScan
  if(scan?.roi){
   scan.roiSource??=corners(scan.roi).map(raw)
   scan.roi=bounds(scan.roiSource.map(project),after.w,after.h)
   scan.rotation=rotation;scan.x=l.x;scan.crop=d.crop.slice()
  }
 }
 for(const n of d.notes)anchor(n,n.x,n.y)
 d.rotation=rotation;d.suggestion=null
 d.log.push({operation:'rotate',from:state.rotation,to:rotation,center:size.map(v=>v/2),
  matrix:after.matrix,interpolation:rotation%90?'bicubic':'exact',crop:d.crop.slice()})
 return d
}
export function outsideCount(d){
 const [x,y,r,b]=d.crop
 const outside=(a,c)=>a<x||a>=r||c<y||c>=b
 return d.notes.filter(n=>outside(n.x,n.y)).length+d.lanes.reduce((sum,l)=>sum+
  +(d.horizontal?l.y<y||l.y>=b:l.x<x||l.x>=r)+l.ticks.filter(t=>outside(t.x??l.x,t.y)).length,0)
}
