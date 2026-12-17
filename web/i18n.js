import {messages} from './messages.js'

const pref='sfs.language'
let locale=/^zh(?:-|$)/i.test(navigator.language)?'zh-CN':'en-US'
try{
 const saved=localStorage.getItem(pref)
 if(['zh-CN','en-US'].includes(saved))locale=saved
}catch{} // Private windows can disable persistent storage.

// Resolve UI labels on access. Never traverse project fields or the SVG scene.
export const ui=Object.create(null)
for(const [key,pair] of Object.entries(messages)){
 Object.defineProperty(ui,key,{get:()=>pair[locale==='zh-CN'?0:1]})
}
export function localize(next){
 if(next){
  locale=next
  try{localStorage.setItem(pref,next)}catch{}
 }
 document.documentElement.lang=locale
 document.querySelector('#language').value=locale
 for(const el of document.querySelectorAll('[data-msg]'))el.textContent=ui[el.dataset.msg]
 for(const attr of ['title','aria-label']){
  const key='data-i18n-'+attr
  for(const el of document.querySelectorAll('['+key+']'))el.setAttribute(attr,ui[el.getAttribute(key)])
 }
}
export const themeName=key=>ui[{'dark-premium':'darkTheme',publication:'paperTheme',presentation:'slidesTheme','lab-report':'reportTheme'}[key]]
export const ladderHint=key=>ui[key]||key
export const laneKind=id=>ui['kind_'+id]
export const matchesKind=(id,value)=>[id,...messages['kind_'+id]].some(s=>
 [s,s.split(' (')[0]].some(v=>v.toLowerCase()===value.toLowerCase()))
