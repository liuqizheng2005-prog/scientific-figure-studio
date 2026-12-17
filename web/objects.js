export const names={title:'实验标题',group:'分组标题',groupBracket:'分组括号',label:'样品名称',template:'模板',primer:'引物',condition:'实验条件',replicate:'重复编号',expected_bp:'预期长度',laneBracket:'泳道括号',tick:'Marker 刻度',guide:'Marker 引导线',note:'自定义文字'}
export const lines=['groupBracket','laneBracket','guide']
export const fonts=['Arial','Helvetica','Verdana','Times New Roman','DejaVu Sans']
export const objectId=(kind,id='')=>kind+':'+id
export const kindOfObject=id=>id.split(':')[0]
export function override(d,id,patch,wholeType=false){
 const kind=kindOfObject(id)
 if(!Object.hasOwn(names,kind))return
 const store=wholeType?(d.typeStyles??={}):(d.objectStyles??={})
 const key=wholeType?kind:id
 if(!patch){delete store[key];return}
 const updated={...store[key],...patch}
 for(const k of Object.keys(updated))if(updated[k]==null)delete updated[k]
 if(Object.keys(updated).length)store[key]=updated
 else delete store[key]
}
export function renameGroup(d,from,to){
 if(!from||!to||from===to)return
 for(const kind of ['group','groupBracket']){
  const old=objectId(kind,from)
  if(d.objectStyles?.[old]){
   override(d,objectId(kind,to),d.objectStyles[old])
   delete d.objectStyles[old]
  }
 }
 if(d.groupColors?.['g:'+from]){
  d.groupColors['g:'+to]=d.groupColors['g:'+from]
  delete d.groupColors['g:'+from]
 }
}
export function validateStyles(d){
 const hex=v=>/^#[0-9a-f]{6}$/i.test(v)
 if(d.figureColor&&!hex(d.figureColor))throw Error('全图颜色无效')
 for(const styles of [d.typeStyles,d.objectStyles]){
  for(const [id,s] of Object.entries(styles||{})){
   if(!Object.hasOwn(names,kindOfObject(id))||!s||typeof s!=='object')throw Error('对象样式无效')
   for(const [k,v] of Object.entries(s)){
    const range={size:[3,70],lw:[.1,3],gap:[0,28],height:[0,28]}[k]
    const options={font:fonts,align:['left','center','right'],dash:['solid','dashed','dotted']}[k]
    const ok=k==='fill'?hex(v):['bold','italic','hidden'].includes(k)?typeof v==='boolean':
     Array.isArray(range)?Number.isFinite(v)&&v>=range[0]&&v<=range[1]:Array.isArray(options)&&options.includes(v)
    if(!ok)throw Error('请核对对象样式 '+k)
   }
  }
 }
}
export function panel(obj,count,scope,esc,opts){
 const {kind,style:s}=obj
 const field=(k,label,type='',attr='')=>'<label>'+label+'<input data-style="'+k+'" type="'+type+'" value="'+esc(s[k])+'" '+attr+'></label>'
 const select=(k,label,options)=>'<label>'+label+'<select data-style="'+k+'">'+opts(options,s[k])+'</select></label>'
 const toggle=(k,label)=>'<label><input type="checkbox" data-style="'+k+'" '+(s[k]?'checked':'')+'>'+label+'</label>'
 const num=(k,label,a,b,step=.5)=>field(k,label,'number','min="'+a+'" max="'+b+'" step="'+step+'"')
 return '<section class="block objectPanel"><h3>'+names[kind]+(count>1?' × '+count:'')+'<span class="spacer"></span><select id="styleScope">'+opts([['object','所选对象'],['type','同类默认']],scope)+'</select></h3>'+
 '<div class="form">'+(lines.includes(kind)?
  num('lw','线宽 pt',.1,3,.1)+select('dash','线型',[['solid','实线'],['dashed','虚线'],['dotted','点线']])+
  (kind==='guide'?'':num('height','括号高度',0,28))+num('gap','文字间距',0,28):
  select('font','字体',fonts.map(f=>[f,f]))+num('size','字号 pt',3,70)+select('align','对齐',[['left','靠左'],['center','居中'],['right','靠右']])+
  '<div class="row">'+toggle('bold','粗体')+toggle('italic','斜体')+'</div>')+
  field('fill','颜色','color')+toggle('hidden','隐藏')+'</div>'+
  '<button class="outline wide" id="resetObject">恢复'+(scope==='type'?'本类':'所选')+'默认样式</button>'+
  '<p>Shift 多选同类。双击文字改内容。单独设置优先于同类默认。</p></section>'
}
