import {ui} from './i18n.js'
export const names={
 get expectedTitle(){return ui.expectedHeading},
 get unit(){return ui.unitTitle},
 get title(){return ui.experimentTitle},
 get group(){return ui.groupTitle},
 get groupBracket(){return ui.groupBracket},
 get label(){return ui.sampleName},
 get template(){return ui.template},
 get primer(){return ui.primerPairAlt},
 get condition(){return ui.experimentalConditions},
 get replicate(){return ui.replicate},
 get expected_bp(){return ui.expectedProductSize},
 get laneBracket(){return ui.laneBracket},
 get tick(){return ui.markerTick},
 get guide(){return ui.leaderLine},
 get note(){return ui.customText}
}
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
 if(d.figureColor&&!hex(d.figureColor))throw Error(ui.invalidFigureColor)
 for(const styles of [d.typeStyles,d.objectStyles]){
  for(const [id,s] of Object.entries(styles||{})){
   if(!Object.hasOwn(names,kindOfObject(id))||!s||typeof s!=='object')throw Error(ui.invalidObjectStyle)
   for(const [k,v] of Object.entries(s)){
    const range={size:[3,70],lw:[.1,3],gap:[0,28],height:[0,28]}[k]
    const options={font:fonts,align:['left','center','right'],dash:['solid','dashed','dotted']}[k]
    const ok=k==='fill'?hex(v):['bold','italic','hidden'].includes(k)?typeof v==='boolean':
     Array.isArray(range)?Number.isFinite(v)&&v>=range[0]&&v<=range[1]:Array.isArray(options)&&options.includes(v)
    if(!ok)throw Error(ui.checkStyleProperty+k)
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
 return '<section class="block objectPanel"><h3>'+names[kind]+(count>1?' × '+count:'')+'<span class="spacer"></span><select id="styleScope">'+opts([['object',ui.selection],['type',ui.typeDefault]],scope)+'</select></h3>'+
 '<div class="form">'+(lines.includes(kind)?
  num('lw',ui.widthPt,.1,3,.1)+select('dash',ui.lineStyle,[['solid',ui.solid],['dashed',ui.dashed],['dotted',ui.dotted]])+
  (kind==='guide'?'':num('height',ui.bracketHeight,0,28))+num('gap',ui.textGap,0,28):
  select('font',ui.font,fonts.map(f=>[f,f]))+num('size',ui.sizePt,3,70)+select('align',ui.alignment,[['left',ui.left],['center',ui.center],['right',ui.right]])+
  '<div class="row">'+toggle('bold',ui.bold)+toggle('italic',ui.italic)+'</div>')+
  field('fill',ui.colorAlt,'color')+toggle('hidden',ui.hide)+'</div>'+
  '<button class="outline wide" id="resetObject">'+(scope==='type'?ui.resetType:ui.resetSelection)+'</button>'+
  '<p>'+(kind==='unit'?ui.unitHelp:kind==='expectedTitle'?ui.expectedHelp:ui.shiftClickSimilarObjectsTo)+'</p></section>'
}
