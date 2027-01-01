import * as view from './viewer.js'
const el=id=>document.getElementById(id)
const $=selector=>document.querySelectorAll(selector)
const body=document.body
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
const title=s=>s.replace(/^nature_/, 'princeton_').replace(/^room_(?=.+_rand$)/,'').replace(/_rand$/,'').replace('livingroom','living_room').replace('diningroom','dining_room').replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())
const time=t=>Math.floor(t/60)+':'+String(t%60).padStart(2,'0')
const names=id=>id.split('-').slice(3,-1).join('-')
const file=(id,path)=>'/files/'+encodeURIComponent(id)+'/'+path.split('/').map(encodeURIComponent).join('/')
const defaults={
  alpine_lake:[95,34,16,62,5,0,false],forest_valley:[85,21,28,88,7,6,false],
  mountain_range:[105,0,12,32,3,0,false],sand_dunes:[25,0,2,0,0,0,false],
  island:[80,65,16,38,3,0,false],karst_caves:[100,0,12,25,0,0,true]
}
const ranges=[['relief','Relief',5,200,' m'],['water','Water',0,95,'%'],['erosion','Erosion',0,60,''],['trees','Woodland',0,100,'%'],['birds','Birds',0,24,''],['herd','Herd size',0,18,'']]
let catalog,jobs=[],selected='',current,active='',mode='render',poll,sequence=0,notifier,hideTimer,panel,forceView=false

async function api(path,data){
 const res=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'})
 if(!res.ok)throw Error(res.status===409?'Another job is running. See History.':'Could not complete request ('+res.status+').')
 return res.json()
}
function notify(text){
 clearTimeout(notifier)
 el('notice').textContent=text
 el('notice').hidden=false
 notifier=setTimeout(()=>el('notice').hidden=true,3600)
}
function fail(error){notify(error.message);console.error(error)}
function reveal(node){
 if(!reduced.matches&&!body.classList.contains('keys'))node.animate([{opacity:0},{opacity:1}],{duration:220,easing:'cubic-bezier(.23,1,.32,1)'})
}
function awake(){
 clearTimeout(hideTimer)
 body.classList.remove('idle')
 hideTimer=setTimeout(()=>{
   if(!panel&&!active&&!document.querySelector('.chrome:hover,:focus-visible')&&current)body.classList.add('idle')
 },3500)
}
function close(){
 if(!panel)return
 el(panel).hidden=true
 document.querySelector('[data-panel="'+panel+'"]').setAttribute('aria-expanded','false')
 panel=null
 awake()
}
function toggle(name){
 const same=panel===name
 close()
 if(same)return
 panel=name
 el(name).hidden=false
 document.querySelector('[data-panel="'+name+'"]').setAttribute('aria-expanded','true')
 if(name==='history')history()
 if(name==='files')downloads()
 el('tip').hidden=true
}
for(const b of $('[data-panel]')){
 b.onclick=()=>toggle(b.dataset.panel)
 b.setAttribute('aria-expanded','false')
}
for(const h of $('.panel h2')){
 const b=document.createElement('button')
 b.innerHTML='<i data-lucide="x"></i>'
 b.setAttribute('aria-label','Close')
 b.onclick=close
 h.append(b)
}
lucide.createIcons()
let tipTimer,tipTime=0
for(const b of $('button[aria-label]')){
 b.onpointerenter=e=>{
   if(e.pointerType!=='mouse'||b.disabled||b.closest('aside'))return
   clearTimeout(tipTimer)
   tipTimer=setTimeout(()=>{
     const tip=el('tip'), rect=b.getBoundingClientRect()
     tip.textContent=b.getAttribute('aria-label')
     tip.hidden=false
     const x=rect.left+(rect.width-tip.offsetWidth)/2
     tip.style.left=Math.max(6,Math.min(innerWidth-tip.offsetWidth-6,x))+'px'
     tip.style.top=(rect.top<55?rect.bottom+8:rect.top-tip.offsetHeight-8)+'px'
   },Date.now()-tipTime<350?0:420)
 }
 b.onpointerleave=()=>{
   clearTimeout(tipTimer)
   if(!el('tip').hidden)tipTime=Date.now()
   el('tip').hidden=true
 }
}
document.addEventListener('pointerdown',e=>{
 body.classList.remove('keys')
 clearTimeout(tipTimer)
 el('tip').hidden=true
 if(!e.target.closest('.panel,[data-panel]'))close()
 awake()
})
document.addEventListener('pointermove',awake)
document.addEventListener('focusin',awake)
for(const [id,name,min,max,unit] of ranges){
 const label=document.createElement('label')
 label.innerHTML=name+'<input type="range" id="'+id+'" min="'+min+'" max="'+max+'"><output></output>'
 el('ranges').append(label)
 el(id).oninput=()=>label.lastElementChild.value=el(id).value+unit
}
function describeRecipe(){
 const full=el('detail').value==='full'
 el('leafRow').hidden=!full
 const light=el('gen').value==='nature_forest'?'Trees':'Scattered cacti'
 el('recipeHint').textContent=full?'Full population with the Princeton simple preset. Allow 20 minutes or more and several GB of disk space.':
   el('detail').value==='terrain'?'Landforms and surface materials without vegetation.':light+' on Princeton terrain. Generation takes several minutes.'
}
el('detail').onchange=describeRecipe
function preset(settings={}){
 const name=el('gen').value
 const values=defaults[name]
 el('nature').hidden=!values
 el('princeton').hidden=el('kind').value!=='Nature'
 el('detail').value=settings.detail||'light'
 el('leaves').checked=settings.leaves??false
 describeRecipe()
 if(values){
   ranges.forEach(([id],i)=>{el(id).value=settings[id]??values[i];el(id).oninput()})
   el('caves').checked=settings.caves??values[6]
 }
 el('preset').textContent=title(name.replace(/^nature_/,''))
}
function category(name){
 const k=el('kind').value
 const names=catalog[k].slice().sort()
 el('gen').replaceChildren(...names.map(n=>new Option(title(n.replace(/^nature_/,'')),n)))
 el('gen').value=name||{Scene:'room_livingroom_rand',Object:'sofa_rand',Material:'bricks_rand'}[k]||names[0]
 preset()
}
function loadSettings(settings){
 if(!settings)return
 const kind=Object.keys(catalog).find(k=>catalog[k].includes(settings.generator))
 if(!kind)return
 el('kind').value=kind
 category(settings.generator)
 preset(settings)
 el('seed').value=settings.seed
 if(settings.aspect)el('aspect').value=settings.aspect
 if(settings.quality)el('level').value=settings.quality
 if(settings.backend&&[...el('backend').options].some(o=>o.value===settings.backend))el('backend').value=settings.backend
 el('render').checked=settings.render??true
 quality()
}
const phonePortrait=matchMedia('(max-width: 720px) and (orientation: portrait)')
function aspect(){
 return el('aspect').value==='auto'?(phonePortrait.matches?'9:16':'16:9'):el('aspect').value
}
function quality(){
 const ratio=aspect()
 const size={draft:512,standard:1024,fine:2048}[el('level').value]
 const short=ratio==='1:1'?size:size*9/16
 el('aspect').options[0].textContent=phonePortrait.matches?'Auto · Portrait 9:16':'Auto · Wide 16:9'
 el('dimensions').textContent=ratio==='9:16'?short+' × '+size+' px':size+' × '+short+' px'
 el('dimensions').hidden=el('aspect').disabled=!el('render').checked
 el('qualityName').textContent=el('render').checked?title(el('level').value):'3D only'
 el('backend').disabled=el('level').disabled=!el('render').checked
}
el('kind').onchange=()=>category()
el('gen').onchange=()=>preset()
el('defaults').onclick=()=>preset()
el('apply').onclick=close
el('render').onchange=el('level').onchange=el('aspect').onchange=quality
phonePortrait.addEventListener('change',quality)
quality()
el('dice').onclick=()=>{
 el('seed').value=crypto.getRandomValues(new Uint32Array(1))[0]%1000000
 notify('Seed '+el('seed').value)
}
function history(){
 const list=el('list')
 list.replaceChildren()
 const observer=new IntersectionObserver(entries=>{
   for(const entry of entries)if(entry.isIntersecting){
     observer.unobserve(entry.target)
     entry.target.loadPreview()
   }
 },{root:el('history')})
 let queue=Promise.resolve()
 for(const id of jobs){
   const b=document.createElement('button')
   const img=new Image()
   img.loading='lazy'
   img.onerror=()=>img.remove()
   b.loadPreview=()=>{
     queue=queue.then(async()=>{
       if(!b.isConnected||panel!=='history')return
       const job=await api('/jobs/'+id)
       if(job.files.includes('Camera/0000.png')){
         img.src=file(id,'Camera/0000.png')
         await img.decode()
       }else img.remove()
       if(job.state!=='Complete')sub.textContent+=' · '+job.state
     }).catch(()=>img.remove())
   }
   const span=document.createElement('span'),sub=document.createElement('small')
   span.textContent=title(names(id))
   sub.textContent='Seed '+id.split('-').at(-1)+' · '+id.slice(4,6)+'/'+id.slice(6,8)+' '+id.slice(9,11)+':'+id.slice(11,13)
   span.append(sub)
   b.append(img,span)
   b.setAttribute('aria-pressed',String(id===selected))
   b.onclick=()=>{close();select(id,true).catch(fail)}
   list.append(b)
   observer.observe(b)
 }
 if(!jobs.length)list.textContent='Your scenes will appear here.'
}
function downloads(){
 const links=el('links')
 links.replaceChildren()
 for(const path of current?.files||[]){
   if(path.endsWith('.tmp.glb'))continue
   const a=document.createElement('a')
   a.textContent=path==='Camera/0000.png'?'Render · PNG':path
   a.href=file(selected,path)
   a.download=title(names(selected))+'-'+selected.split('-').at(-1)+'-'+path.split('/').at(-1)
   links.append(a)
 }
 if(!links.childElementCount)links.textContent='No files yet.'
}
let scale=1,tx=0,ty=0
function pan(){el('picture').style.transform='translate('+tx+'px,'+ty+'px) scale('+scale+')'}
function fit(animated=true){
 if(mode==='model'){view.fit(animated);return}
 const img=el('picture'),old=img.style.transform
 scale=1;tx=ty=0;pan()
 if(animated&&old&&!reduced.matches)img.animate([{transform:old},{transform:img.style.transform}],{duration:200,easing:'cubic-bezier(.23,1,.32,1)'})
}
function zoom(f,x=0,y=0){
 if(mode==='model'){view.zoom(f);return}
 const next=Math.min(15,Math.max(.3,scale*f))
 tx=x+(tx-x)*next/scale
 ty=y+(ty-y)*next/scale
 scale=next
 pan()
}
const picture=el('picture')
picture.onwheel=e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*.0015),e.clientX-innerWidth/2,e.clientY-innerHeight/2)}
const points=new Map()
picture.onpointerdown=e=>{
 picture.setPointerCapture(e.pointerId)
 points.set(e.pointerId,[e.clientX,e.clientY])
}
picture.onpointermove=e=>{
 if(!points.has(e.pointerId))return
 const [x,y]=points.get(e.pointerId)
 if(points.size===1){tx+=e.clientX-x;ty+=e.clientY-y;pan()}
 else{
  const [a,b]=[...points].find(([id])=>id!==e.pointerId)[1]
  zoom(Math.hypot(a-e.clientX,b-e.clientY)/Math.max(1,Math.hypot(a-x,b-y)))
 }
 points.set(e.pointerId,[e.clientX,e.clientY])
}
picture.onlostpointercapture=e=>points.delete(e.pointerId)
picture.oncontextmenu=e=>e.preventDefault()
function controls(){
 const is3d=mode==='model'
 if(!is3d)el('wild').hidden=true
 for(const id of ['home','sky','ortho'])el(id).hidden=!is3d
 el('still').disabled=!current?.files.includes('Camera/0000.png')||current.state==='Running'
 el('model').disabled=!current?.files.includes('scene.blend')||current.state==='Running'
 el('model').setAttribute('aria-pressed',String(is3d))
 el('still').setAttribute('aria-pressed',String(!is3d))
 el('model').title=current?.settings?.detail?'Simplified landscape · open the Blender file for full detail':
   current&&!current.files.includes('terrain.json')?'Clay model · use Render for procedural materials':'Interactive 3D model'
 el('go').disabled=!!active
 el('go').querySelector('span').textContent=active?'Working…':'Generate'
 el('tools').hidden=!current||current.state==='Running'||current.state==='Failed'&&!current.files.includes('scene.blend')
}
async function display(target){
 const id=selected
 if(!current)return
 close()
 view.cancel()
 mode=target
 controls()
 const is3d=target==='model'
 if(is3d&&!current.files.includes('view.glb')){
   forceView=true
   try{await api('/jobs/'+id+'/view',{});await select(id,false,true)}
   catch(e){forceView=false;throw e}
   return
 }
 picture.hidden=is3d
 el('viewport').hidden=!is3d
 el('progress').hidden=true
 el('empty').hidden=true
 if(is3d){
   notify('Loading 3D model…')
   try{
     await view.load(file(id,'view.glb'))
     if(id===selected&&mode==='model'){el('notice').hidden=true;reveal(el('viewport'))}
   }catch(e){
     if(id===selected&&mode==='model'){
       if(!el('still').disabled)await display('render')
       notify('3D unavailable. Check WebGL or download the GLB.')
       console.error(e)
     }
   }
 }else{
   const url=file(id,'Camera/0000.png')
   picture.src=url
   fit(false)
   await picture.decode()
   if(id!==selected||mode!=='render')return
   el('ambient').style.backgroundImage='url("'+url+'")'
   reveal(picture)
 }
 awake()
}
el('model').onclick=()=>display('model').catch(fail)
el('still').onclick=()=>display('render').catch(fail)
el('fit').onclick=e=>fit(e.detail!==0)
el('ortho').onclick=view.projection
el('sky').onclick=view.toggleSky
el('wild').onclick=e=>notify(view.wildlife(e.detail!==0))
el('plus').onclick=()=>zoom(1.28)
el('minus').onclick=()=>zoom(1/1.28)
async function fullscreen(){
 close()
 if(body.classList.toggle('immersive')){
   try{await document.documentElement.requestFullscreen()}catch{ /* Embedded Pinokio view fills its frame. */ }
 }else if(document.fullscreenElement)await document.exitFullscreen()
 awake()
}
el('full').onclick=fullscreen
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)body.classList.remove('immersive')})
el('stage').ondblclick=()=>{if(body.classList.contains('immersive'))fullscreen()}
document.onkeydown=e=>{
 body.classList.add('keys')
 awake()
 if(e.key==='Escape'){
   if(body.classList.contains('immersive'))fullscreen()
   else close()
   return
 }
 if(e.ctrlKey||e.metaKey||e.altKey||e.target.matches('input,select')||e.repeat)return
 switch(e.key.toLowerCase()){
 case 'f':fullscreen();break
 case 'a':fit(false);break
 case 'o':if(mode==='model')view.projection();break
 case 'home':if(mode==='model')view.home(false);break
 }
}
function track(job){
 const p=job.progress
 const running=job.state==='Running'
 el('progress').hidden=false
 el('phase').textContent=running?(p?.stage||'Starting…'):job.state
 el('pct').textContent=running?(p?.percent||0)+'%':''
 el('fill').style.transform='scaleX('+(p?.percent||0)/100+')'
 el('elapsed').textContent=running?time(p?.elapsed||0)+' elapsed':'Open the log for details.'
 el('eta').textContent=!running?'':p?.remaining==null?'Recalculating…':'About '+time(Math.max(1,p.remaining))+' left'
 el('log').textContent=job.log
 el('log').scrollTop=el('log').scrollHeight
}
function schedule(token,callback){
 clearTimeout(poll)
 poll=setTimeout(async()=>{
   if(token!==sequence)return
   try{await callback()}catch(e){fail(e);schedule(token,callback)}
 },850)
}
async function select(id,restore=false,viewJob=false){
 const token=++sequence
 clearTimeout(poll)
 if(!viewJob)forceView=false
 selected=id
 view.cancel()
 el('empty').hidden=el('viewport').hidden=picture.hidden=el('progress').hidden=true
 const refresh=async()=>{
   const [info,job]=await Promise.all([api('/jobs'),api('/jobs/'+id)])
   if(token!==sequence)return
   current=job
   jobs=info.jobs
   active=info.active
   if(restore){
     loadSettings(job.settings||{generator:names(id),seed:Number(id.split('-').at(-1))})
     restore=false
   }
   controls()
   if(job.settings?.detail&&job.state==='Complete')el('buildHint').hidden=true
   if(panel==='files')downloads()
   el('title').textContent=title(names(id))
   el('subtitle').textContent=['Seed '+id.split('-').at(-1),job.renderer,job.settings?.render?title(job.settings.quality):null].filter(Boolean).join('  ·  ')
   if(job.state==='Running'){
     track(job)
     schedule(token,refresh)
     return
   }
   const requested=forceView
   forceView=false
   if(requested&&!job.files.includes('view.glb')){
     track({...job,state:'3D export failed'})
   }else if(job.state!=='Complete'&&!requested){
     track(job)
   }else if(requested||!job.files.includes('Camera/0000.png')){
     if(job.files.includes('view.glb')||job.files.includes('scene.blend'))await display('model')
     else track({...job,state:'No model available'})
   }else await display('render')
   if(active){
     const watch=async()=>{
       const info=await api('/jobs')
       if(token!==sequence)return
       jobs=info.jobs;active=info.active
       controls()
       if(active)schedule(token,watch)
       else notify('Generation finished. Open History to view it.')
     }
     schedule(token,watch)
   }
 }
 await refresh()
}
el('go').onclick=async()=>{
 if(!el('seed').checkValidity()){
   if(panel!=='edit')toggle('edit')
   el('seed').reportValidity()
   return
 }
 el('go').disabled=true
 close()
 const config={generator:el('gen').value,seed:+el('seed').value,render:el('render').checked,
               backend:el('backend').value,quality:el('level').value,aspect:aspect()}
 if(el('kind').value==='Nature'){
   config.detail=el('detail').value
   config.leaves=config.detail==='full'&&el('leaves').checked
 }
 if(el('kind').value==='Terrain'){
   for(const [id] of ranges)config[id]=+el(id).value
   config.caves=el('caves').checked
 }
 try{
   const job=await api('/jobs',config)
   await select(job.id)
 }catch(e){el('go').disabled=false;fail(e)}
}
async function init(){
 el('go').disabled=true
 const [c,d,info]=await Promise.all([api('/catalog'),api('/device'),api('/jobs')])
 catalog=c
 if(d.backend==='CUDA')el('backend').add(new Option(d.gpu+' · CUDA','CUDA',true,true),0)
 el('buildHint').hidden=d.nature_ready
 for(const k of ['Terrain','Nature','Scene','Object','Material']){
   if(c[k])el('kind').add(new Option(({Terrain:'Studio terrain',Nature:'Princeton Nature',Scene:'Indoor scenes'})[k]||k,k))
 }
 category()
 jobs=info.jobs
 active=info.active
 controls()
 if(active||jobs.length)await select(active||jobs[0],true)
 else{el('empty').hidden=false;toggle('edit')}
}
init().catch(fail)
