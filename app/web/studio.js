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
let queued=[],catalog,jobs=[],selected='',current,active='',mode='render',poll,sequence=0,notifier,hideTimer,panel,forceView=false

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
 el('guide').hidden=true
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
 if(name==='quality'){quality();explain(el('level'))}
 if(name==='edit')explain(el('gen'))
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
const guidance={
 Terrain:'Shape a landscape with sliders for elevation, water, vegetation and wildlife.',
 Nature:'Princeton builds the land first, then refines the surface and adds plants. This can take several minutes.',
 Scene:'Generate a furnished space or an arrangement of objects. Some presets build an entire house.',
 Object:'Study one generated asset from any angle.',
 Material:'Inspect a procedural finish wrapped around a sphere.',
 seed:'Reuse this number with the same settings to repeat a layout. Roll the dice for a variation.',
 detail:'Terrain only skips planting. Light adds a few species. Full runs the more expensive population stages.',
 leaves:'Adds falling leaf particles to the full scene. The model captures a single frame.',
 relief:'Raise the peaks or flatten the land. The value is measured in meters.',
 erosion:'More passes wear down slopes and cut deeper channels.',
 trees:'Increase woodland density on suitable ground.',
 water:'Raise the waterline to flood low ground.',
 birds:'Set how many birds fly above the terrain.',
 herd:'Set how many grazing animals to place on land.',
 caves:'Cut openings into steep terrain.',
 alpine_lake:'A mountain basin with water and wooded slopes.',
 forest_valley:'A low river valley surrounded by trees and grazing grounds.',
 karst_caves:'Steep ridges with openings carved into rock.',
 nature_forest:'Princeton forest with trees distributed across uneven ground.',
 nature_desert:'Dry Princeton terrain with scattered cacti when planted.'
}
window.addEventListener('resize',()=>explain(el('gen')))
function explain(input){
 if(!input||!['edit','quality'].includes(panel))return
 if(panel==='quality')input=el('level')
 const guide=el('guide'),kind=el('kind').value
 const key=input.id==='kind'?kind:input.id==='gen'?input.value:input.id
 const small=innerWidth<=720
 const parent=small?el(panel):document.body
 if(guide.parentNode!==parent)parent.append(guide)
 guide.hidden=false
 guide.querySelector('strong').textContent=input.selectedOptions?.[0]?.text||input.labels?.[0]?.firstChild.textContent||title(key)
 guide.querySelector('p').textContent=input.id==='level'?
   (kind==='Terrain'?'Use relief and erosion to change the land. The grid size stays fixed.':
   ['Quick checks at 512 px.','Balanced detail at 1024 px.','Close inspection at 2048 px. Larger models take longer to build and load.'][input.selectedIndex]):
   guidance[key]||title(key)+' · '+guidance[kind]
 const peak=78-Number(el('relief').value)*.29
 const sea=102-Number(el('water').value)*.78
 const trees=Math.ceil(+el('trees').value/12)
 const landscape=kind==='Terrain'||kind==='Nature'
 const shape=input.id==='level'?
   Array.from({length:[6,12,24][input.selectedIndex]},(_,i)=>{
     const width=220/[6,12,24][input.selectedIndex],x=i*width
     return '<rect x="'+x+'" y="'+(54+27*Math.cos(x/21))+'" width="'+(width-.6)+'" height="100" fill="#aaca83"/>'
   }).join(''):landscape?
   '<path fill="#678c82" d="M0 87L65 '+peak+'L119 76L167 38L220 81V104H0Z"/><path fill="#84cce0" opacity=".8" d="M0 '+sea+'H220V104H0Z"/>'+
   Array.from({length:kind==='Nature'?(el('detail').value==='terrain'?0:5):trees},(_,i)=>'<path fill="#cbf28c" transform="translate('+(13+i*22)+' '+(73+i%3*6)+')" d="M0 0l7 -20 7 20Z"/>').join(''):
   kind==='Material'?'<circle cx="110" cy="52" r="38" fill="url(#finish)"/>':
   '<path fill="#88b2a6" d="M45 35l62 -23 68 23v41l-68 20 -62 -21Z"/><path fill="#c8ed9c" d="M45 35l62 -23 68 23 -68 22Z"/><path fill="#416c67" d="M107 57l68 -22v41l-68 20Z"/>'
 guide.querySelector('svg').innerHTML='<defs><radialGradient id="finish" cx=".3" cy=".3" r=".7"><stop stop-color="#dcffa2"/><stop offset="1" stop-color="#35605d"/></radialGradient></defs>'+shape
}
for(const evt of ['pointerover','focusin','input','change']){
 el('edit').addEventListener(evt,e=>{const input=e.target.closest('label')?.control||e.target;if(input.matches('input,select')&&input.closest('#edit'))explain(input)})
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
 quality()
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
 if(settings.quality)el('level').value=settings.quality
}
let estimateToken=0
async function quality(){
 const token=++estimateToken
 const level=el('level').value
 el('qualityName').textContent=el('kind').value==='Terrain'?'Estimate':title(level)
 if(panel!=='quality')return
 el('detailHint').textContent=el('kind').value==='Terrain'?'Studio terrain uses built-in biome colors. Detail is fixed.':
   'Controls texture size on smaller models and terrain resolution in Princeton Nature. Dense meshes use vertex colors.'
 el('level').disabled=el('kind').value==='Terrain'
 el('estimate').textContent='Estimating…'
 try{
   const result=await api('/estimate',configuration())
   if(token===estimateToken){
     const duration=result.seconds<60?result.seconds+' sec':Math.ceil(result.seconds/60)+' min'
     el('estimate').textContent='About '+duration+' to generate · excludes queue time'
   }
 }catch{if(token===estimateToken)el('estimate').textContent='Estimate unavailable'}
}
el('kind').onchange=()=>category()
el('gen').onchange=()=>preset()
el('defaults').onclick=()=>preset()
el('apply').onclick=close
el('level').onchange=()=>{quality();explain(el('level'))}
quality()
el('dice').onclick=()=>{
 el('seed').value=crypto.getRandomValues(new Uint32Array(1))[0]%1000000
 notify('Seed '+el('seed').value)
}
function syncJobs(info){
 const changed=active!==info.active||String(queued)!==String(info.queued||[])
 jobs=info.jobs
 active=info.active
 queued=info.queued||[]
 if(changed&&panel==='history')history()
}
async function changeQueue(path){
 await api(path,{})
 syncJobs(await api('/jobs'))
 controls()
}
el('clearQueue').onclick=()=>changeQueue('/queue/clear').catch(fail)
function history(){
 el('clearQueue').hidden=!queued.length
 const list=el('list')
 list.replaceChildren()
 const observer=new IntersectionObserver(entries=>{
   for(const entry of entries)if(entry.isIntersecting){
     observer.unobserve(entry.target)
     entry.target.loadPreview()
   }
 },{root:el('history')})
 let queue=Promise.resolve()
 for(const id of new Set([active,...queued,...jobs].filter(Boolean))){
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
       if(job.state!=='Complete'&&id!==active&&!queued.includes(id))sub.textContent+=' · '+job.state
     }).catch(()=>img.remove())
   }
   const span=document.createElement('span'),sub=document.createElement('small')
   span.textContent=title(names(id))
   sub.textContent='Seed '+id.split('-').at(-1)+' · '+id.slice(4,6)+'/'+id.slice(6,8)+' '+id.slice(9,11)+':'+id.slice(11,13)
   if(id===active)sub.textContent+=' · Running'
   else if(queued.includes(id))sub.textContent+=' · Queued #'+(queued.indexOf(id)+1)
   span.append(sub)
   b.append(img,span)
   b.setAttribute('aria-pressed',String(id===selected))
   b.onclick=()=>{close();select(id,true).catch(fail)}
   const row=document.createElement('div')
   row.className='jobRow'
   row.append(b)
   if(id===active||queued.includes(id)){
     const cancel=document.createElement('button')
     cancel.textContent='Cancel'
     cancel.onclick=()=>{cancel.disabled=true;changeQueue('/jobs/'+id+'/cancel').catch(fail)}
     row.append(cancel)
   }
   list.append(row)
   observer.observe(b)
 }
 if(!jobs.length)list.textContent='Your scenes will appear here.'
}
function downloads(){
 const links=el('links')
 links.replaceChildren()
 for(const [path,label] of Object.entries({'view.glb':'3D model · GLB','scene.blend':'Blender project · BLEND','Camera/0000.png':'Preview · PNG'})){
   if(!current?.files.includes(path))continue
   const a=document.createElement('a')
   a.textContent=label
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
 el('compass').hidden=!is3d
 document.querySelector('.modes').hidden=el('still').disabled
 el('go').disabled=false
 el('go').querySelector('span').textContent=active?'Queue job':'Generate'
 el('tools').hidden=!current||['Running','Queued','Cancelled'].includes(current.state)||!current.files.includes('scene.blend')
}
async function display(target){
 const id=selected
 if(!current)return
 if(!['edit','quality','history'].includes(panel))close()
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
 let shown=false
 el("progress").classList.remove("overModel")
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
   syncJobs(info)
   if(restore){
     loadSettings(job.settings||{generator:names(id),seed:Number(id.split('-').at(-1))})
     quality()
     restore=false
   }
   controls()
   if(job.settings?.detail&&job.state==='Complete')el('buildHint').hidden=true
   if(panel==='files')downloads()
   el('title').textContent=title(names(id))
   el('subtitle').textContent=['Seed '+id.split('-').at(-1),job.settings?.quality?title(job.settings.quality):null].filter(Boolean).join('  ·  ')
   if(job.state==='Running'||job.state==='Queued'){
     track(job)
     if(job.landscape){
       el('phase').textContent+=' · Initial terrain'
       if(!shown){
         shown=true
         el('viewport').hidden=false
         el('progress').classList.add('overModel')
         view.load(file(id,'coarse/view.glb')).catch(()=>{if(token===sequence)el('progress').classList.remove('overModel')})
       }
     }
     if(job.state==='Queued')el('elapsed').textContent='Waiting · '+(queued.indexOf(id)+1)+' in line'
     schedule(token,refresh)
     return
   }
   if(shown){view.cancel();el("viewport").hidden=true;el("progress").classList.remove("overModel")}
   const requested=forceView
   forceView=false
   if(requested&&!job.files.includes('view.glb')){
     track({...job,state:'3D export failed'})
   }else if(job.state!=='Complete'&&!requested){
     track(job)
   }else if(requested||job.files.includes('view.glb')||!job.files.includes('Camera/0000.png')){
     if(job.files.includes('view.glb')||job.files.includes('scene.blend'))await display('model')
     else track({...job,state:'No model available'})
   }else await display('render')
   if(active){
     const watch=async()=>{
       const info=await api('/jobs')
       if(token!==sequence)return
       syncJobs(info)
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
 const config=configuration()
 try{
   const job=await api('/jobs',config)
   if(job.position>0&&selected===active){
     syncJobs(await api('/jobs'))
     controls()
     notify('Queued · '+job.position+' waiting')
   }else await select(job.id)
 }catch(e){el('go').disabled=false;fail(e)}
}
function configuration(){
 const config={generator:el('gen').value,seed:+el('seed').value,render:false,
               quality:el('level').value,aspect:matchMedia('(max-width:720px) and (orientation:portrait)').matches?'9:16':'16:9'}
 if(el('kind').value==='Nature'){
   config.detail=el('detail').value
   config.leaves=config.detail==='full'&&el('leaves').checked
 }
 if(el('kind').value==='Terrain'){
   for(const [id] of ranges)config[id]=+el(id).value
   config.caves=el('caves').checked
 }
 return config
}
async function init(){
 el('go').disabled=true
 const [c,d,info]=await Promise.all([api('/catalog'),api('/device'),api('/jobs')])
 catalog=c
 el('buildHint').hidden=d.nature_ready
 for(const k of ['Terrain','Nature','Scene','Object','Material']){
   if(c[k])el('kind').add(new Option(({Terrain:'Studio terrain',Nature:'Princeton Nature',Scene:'Indoor scenes'})[k]||k,k))
 }
 category()
 syncJobs(info)
 controls()
 if(active||jobs.length)await select(active||jobs[0],true)
 else{el('empty').hidden=false;toggle('edit')}
}
init().catch(fail)
