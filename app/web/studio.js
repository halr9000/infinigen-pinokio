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
 if(res.status===429)throw Error('Queue full. Wait for a job to finish or use a smaller batch.')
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
 if(name==='create'){
   useOpen=false
   const pending=pendingOutputs.get(selected)
   chooseOutput(pending&&matchesDraft(configuration(),pending.config)?pending.type:'scene').catch(fail)
 }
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
 batchCount:'Make 2 to 16 scenes using the current settings. The worker generates one at a time.',
 batchStep:'Add this number to the seed for each scene. A step of 2 makes seeds 0, 2, 4 and so on.',
 seed:'Reuse this number with the same settings to repeat a layout. Roll the dice for a variation.',
 light:'Add a sparse population of trees or cacti to the terrain.',
 full:'Run the full population recipe. Allow extra time and several GB of disk space.',
 terrain:'Generate landforms and surface materials without vegetation.',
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
 island:'An isolated landmass surrounded by ocean. Raise the waterline to shrink the coast.',
 mountain_range:'High ridges and deep passes with sparse woodland and open slopes.',
 sand_dunes:'Low rolling sand ridges with dry valleys and no trees or water by default.',
 karst_caves:'Steep ridges with openings carved into rock.',
 nature_forest:'Princeton forest with trees distributed across uneven ground.',
 nature_desert:'Dry Princeton terrain with scattered cacti when planted.'
}
window.addEventListener('resize',()=>explain(el('gen')))
function explain(input,option){
 if(!input||panel!=='edit')return
 const guide=el('guide'),kind=input.id==='kind'&&option?option.value:el('kind').value
 const key=input.id==='kind'?kind:['gen','detail'].includes(input.id)?(option?.value||input.value):input.id
 const small=innerWidth<=720
 const parent=small?el(panel):document.body
 if(guide.parentNode!==parent)parent.append(guide)
 guide.hidden=false
 guide.querySelector('strong').textContent=option?.text||input.selectedOptions?.[0]?.text||input.labels?.[0]?.firstChild.textContent||title(key)
 guide.querySelector('p').textContent=guidance[key]||title(key)+' · '+guidance[kind]
 const preview=key==='nature_desert'?defaults.sand_dunes:key==='nature_forest'?defaults.forest_valley:option&&defaults[key]
 const density=input.id==='detail'?key:el('detail').value
 const peak=78-Number(preview?.[0]??el('relief').value)*.29
 const sea=102-Number(preview?.[1]??el('water').value)*.78
 const trees=Math.ceil(Number(preview?.[3]??el('trees').value)/12)
 const landscape=kind==='Terrain'||kind==='Nature'
 const shape=landscape?
   '<path fill="#678c82" d="M0 87L65 '+peak+'L119 76L167 38L220 81V104H0Z"/><path fill="#84cce0" opacity=".8" d="M0 '+sea+'H220V104H0Z"/>'+
   Array.from({length:kind==='Nature'?(density==='terrain'?0:density==='full'?10:5):trees},(_,i)=>'<path fill="#cbf28c" transform="translate('+(13+i*22)+' '+(73+i%3*6)+')" d="M0 0l7 -20 7 20Z"/>').join(''):
   kind==='Material'?'<circle cx="110" cy="52" r="38" fill="url(#materialGradient)"/>':
   '<path fill="#88b2a6" d="M45 35l62 -23 68 23v41l-68 20 -62 -21Z"/><path fill="#c8ed9c" d="M45 35l62 -23 68 23 -68 22Z"/><path fill="#416c67" d="M107 57l68 -22v41l-68 20Z"/>'
 guide.querySelector('svg').innerHTML='<defs><radialGradient id="materialGradient" cx=".3" cy=".3" r=".7"><stop stop-color="#dcffa2"/><stop offset="1" stop-color="#35605d"/></radialGradient></defs>'+shape
}
for(const evt of ['pointerover','focusin','input','change']){
 el('edit').addEventListener(evt,e=>{const input=e.target.closest('label')?.control||e.target;if(input.matches('input,select')&&input.closest('#edit'))explain(input)})
}
for(const id of ['gen','kind','detail']){
 const select=el(id)
 for(const event of ['pointerover','focusin']){
   select.addEventListener(event,e=>{
     if(e.target.tagName==='OPTION'){
       e.stopPropagation()
       explain(select,e.target)
     }
   })
 }
 select.addEventListener('change',()=>explain(select))
 select.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&select.matches(':open')){
     e.stopPropagation()
     explain(select)
   }
 })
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
 el("batchOptions").open=false
 if(!settings)return
 const kind=Object.keys(catalog).find(k=>catalog[k].includes(settings.generator))
 if(!kind)return
 el('kind').value=kind
 category(settings.generator)
 preset(settings)
 el('seed').value=settings.seed
 if(settings.quality)el('level').value=settings.quality
}
let estimates={},queueTimer,renderEstimate=0,sceneEstimate=0,shotToken=0
let estimateToken=0
async function quality(){
 sceneEstimate=0
 const token=++estimateToken
 if(panel!=='create'||el('quality').hidden)return
 el('detailHint').textContent=outputType!=='scene'?
   'Build this scene first, then frame your '+(outputType==='image'?'image':'video')+' in 3D. The estimate covers only the build.':
   el('kind').value==='Terrain'?'Build an interactive landscape and save its Blender file.':
   'Generate a 3D model and Blender file. Detail controls texture size or terrain resolution.'
 el('level').closest('label').hidden=el('level').disabled=el('kind').value==='Terrain'
 el('estimate').textContent='Estimating…'
 try{
   const result=await api('/estimate',configuration())
   if(token===estimateToken){
     sceneEstimate=result.seconds
     updateEstimates()
   }
 }catch{if(token===estimateToken)el('estimate').textContent='Estimate unavailable'}
}
el('kind').onchange=()=>category()
el('gen').onchange=()=>preset()
el('defaults').onclick=()=>preset()
el('apply').onclick=close
el('level').onchange=()=>chooseOutput(outputType).catch(fail)
quality()
el('dice').onclick=()=>{
 el('seed').value=crypto.getRandomValues(new Uint32Array(1))[0]%1000000
 batchRange()
}
function duration(seconds){
 if(seconds==null)return 'estimating…'
 if(seconds<60)return Math.max(1,Math.ceil(seconds))+' sec'
 const min=Math.ceil(seconds/60)
 return min<60?min+' min':Math.floor(min/60)+' h '+min%60+' min'
}
function totalWait(ids){
 return ids.some(id=>estimates[id]==null)?null:ids.reduce((n,id)=>n+estimates[id],0)
}
function updateEstimates(){
 const ahead=active?totalWait([active,...queued]):0
 const wait=!active?'':ahead==null?' · queue time pending':' + '+duration(ahead)+' in queue'
 if(panel==='create'&&!el('shotPanel').hidden&&renderEstimate)el('shotEstimate').textContent=outputLabel()+' · about '+duration(renderEstimate)+wait
 if(panel==='create'&&!el('quality').hidden&&sceneEstimate)el('estimate').textContent='3D scene · about '+duration(sceneEstimate)+wait
}
el('queueBadge').onclick=()=>toggle('history')
async function watchQueue(){
 try{
   const info=await api('/jobs')
   syncJobs(info)
   controls()
   if(!active)notify('Queue finished. Open History for results.')
 }catch{queueTimer=setTimeout(watchQueue,2500)}
}
function syncJobs(info){
 const changed=active!==info.active||String(queued)!==String(info.queued||[])
 jobs=info.jobs
 active=info.active
 queued=info.queued||[]
 estimates=info.estimates||{}
 const badge=el('queueBadge')
 if(panel==='create'&&!el('shotPanel').hidden)renderLabel()
 badge.hidden=!active||selected===active&&queued.length===0
 if(active){
   const total=totalWait([active,...queued])
   badge.textContent=(info.progress?.percent||0)+'% · '+title(names(active))+(queued.length?' + '+queued.length+' queued':'')+' · '+(total==null?'Estimating…':'~'+duration(total)+' left')
 }
 updateEstimates()
 clearTimeout(queueTimer)
 if(active)queueTimer=setTimeout(watchQueue,1600)
 if(changed&&panel==='history')history()
 else if(panel==='history'){
   for(const item of $('#list [data-eta]')){
     const seconds=estimates[item.dataset.eta]
     item.textContent=seconds==null?'':' · ~'+duration(seconds)
   }
 }
}
async function changeQueue(path){
 await api(path,{})
 syncJobs(await api('/jobs'))
 controls()
}
el('clearQueue').onclick=()=>changeQueue('/queue/clear').catch(fail)
let batchVersion=0
async function batchStatus(){
 const key=el('batchId').value
 if(!key)return
 const version=++batchVersion
 const {items}=await api('/batches/'+key)
 if(version!==batchVersion)return
 const done=items.filter(i=>i.state==='Complete').length
 const busy=items.some(i=>['Queued','Running'].includes(i.state))
 const first=items[0].recipe
 el('batchSummary').textContent=title(first.generator)+' · Seeds '+first.seed+' – '+items.at(-1).recipe.seed+' · '+done+' of '+items.length+' complete'
 const button=el('batchAction')
 button.hidden=done===items.length
 button.textContent=busy?'Cancel batch':'Resume unfinished'
 button.onclick=async()=>{
   button.disabled=true
   try{
     await changeQueue('/batches/'+key+(busy?'/cancel':'/resume'))
     await batchStatus()
   }catch(e){fail(e)}finally{button.disabled=false}
 }
 el('batchDownload').href='/batches/'+key
 el('batchDownload').download=key+'.json'
}
async function loadBatches(){
 const response=await fetch('/batches',{cache:'no-store'})
 if(response.status===404){el('batchHistory').hidden=true;return}
 if(!response.ok)throw Error('Could not load batch history.')
 const {ids}=await response.json()
 const list=el('batchId'),previous=list.value
 el('batchHistory').hidden=!ids.length
 if(ids.length){
   list.replaceChildren(...ids.map(id=>new Option(id.slice(0,8)+' · '+id.slice(9,11)+':'+id.slice(11,13)+':'+id.slice(13,15),id)))
   if(ids.includes(previous))list.value=previous
   await batchStatus()
 }
}
el('batchId').onchange=()=>batchStatus().catch(fail)
function history(){
 loadBatches().catch(fail)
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
       const thumbnail=['Camera/0000.png','render.png'].find(path=>job.files.includes(path))
       if(thumbnail){
         img.src=file(id,thumbnail)
         await img.decode()
       }else img.remove()
       if(job.settings?.shot){
         const shot=job.settings.shot
         span.firstChild.nodeValue=title(shot.motion)+' · '+title(shot.quality)
       }
       if(job.state!=='Complete'&&id!==active&&!queued.includes(id))sub.textContent+=' · '+job.state
     }).catch(()=>img.remove())
   }
   const span=document.createElement('span'),sub=document.createElement('small')
   span.textContent=title(names(id))
   sub.textContent='Seed '+id.split('-').at(-1)+' · '+id.slice(4,6)+'/'+id.slice(6,8)+' '+id.slice(9,11)+':'+id.slice(11,13)
   if(id===active)sub.textContent+=' · Running'
   else if(queued.includes(id))sub.textContent+=' · Queued #'+(queued.indexOf(id)+1)
   if(id===active||queued.includes(id)){
     const eta=document.createElement('span')
     eta.dataset.eta=id
     eta.textContent=estimates[id]==null?'':' · ~'+duration(estimates[id])
     sub.append(eta)
   }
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
let cameras={},lastMotion='orbit'
function outputLabel(){
 return el('motion').value==='still'?'PNG image':+el('lastFrame').value>+el('firstFrame').value?'MP4 video':'Single frame · PNG'
}
let outputType='scene',useOpen=false,choiceToken=0
// Preserve the intended output while the user frames a newly built scene.
const pendingOutputs=new Map()
function matchesDraft(config,saved){
 return Object.keys(config).every(key=>{
   if(key==='render'||key==='aspect'||(key==='quality'&&el('kind').value==='Terrain'))return true
   return config[key]===saved[key]
 })
}
function subject(){
 const config=configuration()
 const model=current?.sourceScene||current
 const ready=model?.state==='Complete'&&model.files.includes('view.glb')&&model.files.includes('scene.blend')
 const saved=model?.settings||{}
 const same=ready&&matchesDraft(config,saved)
 const draft=title(config.generator)+' · Seed '+config.seed
 const choice=el('subjectChoice')
 choice.hidden=!ready||same
 el('sourceLabel').hidden=!choice.hidden
 el('sourceLabel').textContent=draft
 if(!choice.hidden){
   choice.replaceChildren(new Option('Draft · '+draft,'draft'),
     new Option('Open · '+title(names(sceneId()))+' · Seed '+sceneId().split('-').at(-1),'open'))
   choice.value=useOpen?'open':'draft'
 }else useOpen=false
 return same||useOpen
}
el('subjectChoice').onchange=()=>{
 useOpen=el('subjectChoice').value==='open'
 chooseOutput(outputType).catch(fail)
}
el('showScene').onclick=()=>{
 close()
 if(mode!=='model')display('model').catch(fail)
}
async function chooseOutput(type){
 const ticket=++choiceToken
 outputType=type
 const scene=type==='scene'
 const available=subject()
 const camera=!scene&&available
 for(const [id,value] of [['buildScene','scene'],['shoot','image'],['videoBtn','video']]){
   el(id).setAttribute('aria-pressed',String(type===value))
 }
 el('quality').hidden=camera||useOpen
 el('existingScene').hidden=!scene||!useOpen
 el('shotFooter').hidden=el('shotPanel').hidden=true
 el('shotPanel').scrollTop=0
 el('quality').scrollTop=0
 if(!camera){
   if(!useOpen)quality()
   return
 }
 if(mode!=='model'){
   await display('model')
   if(ticket!==choiceToken||mode!=='model'||panel!=='create')return
 }
 el('shotFooter').hidden=el('shotPanel').hidden=false
 if(el('motion').value!=='still')lastMotion=el('motion').value
 el('motion').value=type==='image'?'still':lastMotion
 el('motionRow').hidden=type==='image'
 el('nameView').hidden=true
 loadCameras().catch(fail)
 shotOptions()
}
el('buildScene').onclick=()=>chooseOutput('scene')
el('shoot').onclick=()=>chooseOutput('image').catch(fail)
el('videoBtn').onclick=()=>chooseOutput('video').catch(fail)

async function loadCameras(){
 const id=sceneId()
 const saved=await api('/jobs/'+id+'/cameras')
 if(id!==sceneId())return
 cameras=saved
 el('views').replaceChildren(new Option('Current view',''),...Object.keys(saved).sort().map(name=>new Option(name,name)))
 el('removeView').hidden=true
}
function setShot(shot){
 el('motion').value=shot.motion
 el('seconds').value=String(shot.seconds||4)
 el('finish').value=shot.quality
 el('firstFrame').value=shot.first||1
 el('lastFrame').value=shot.motion==='still'?+el('seconds').value*24:shot.last||shot.frames
 el('stereo').checked=!!shot.stereo
 el('sequence').checked=!!shot.sequence
 el('annotations').checked=!!shot.annotations
 el('baseline').value=Math.round(1000*(shot.baseline||.065))
}
el('views').onchange=()=>{
 const shot=cameras[el('views').value]
 el('removeView').hidden=!shot
 if(!shot)return
 view.restoreShot(shot)
 const asImage=el('motion').value==='still'
 setShot(shot)
 if(asImage)el('motion').value='still'
 else if(shot.motion==='still')el('motion').value=lastMotion
 shotOptions()
}
el('saveView').onclick=()=>{
 el('nameView').hidden=!el('nameView').hidden
 if(!el('nameView').hidden){el('viewName').value='';el('viewName').focus()}
}
el('nameView').onsubmit=async e=>{
 e.preventDefault()
 const name=el('viewName').value.trim()
 if(!name||Object.hasOwn(cameras,name)){notify('Choose a new camera name.');return}
 if(!validShot()){notify('Check the frame range and spacing.');return}
 try{
   await api('/jobs/'+sceneId()+'/cameras',{...shotData(),name})
   await loadCameras()
   el('views').value=name
   el('removeView').hidden=false
   el('nameView').hidden=true
   el('views').focus({preventScroll:true})
 }catch(e){fail(e)}
}
el('removeView').onclick=async()=>{
 const name=el('views').value
 if(!name||!confirm('Delete camera “'+name+'”?'))return
 try{
   const res=await fetch('/jobs/'+sceneId()+'/cameras',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})})
   if(!res.ok)throw Error('Could not delete camera.')
   await loadCameras()
 }catch(e){fail(e)}
}
function shotData(){
 const movie=el('motion').value!=='still'
 return {...view.snapshot(),motion:el('motion').value,quality:el('finish').value,seconds:+el('seconds').value,
   first:movie?+el('firstFrame').value:1,last:movie?+el('lastFrame').value:1,
   sequence:el('sequence').checked,annotations:el('annotations').checked,stereo:el('stereo').checked,
   baseline:el('stereo').checked?+el('baseline').value/1000:.065}
}
function validShot(){
 const data=shotData()
 return Number.isInteger(data.first)&&Number.isInteger(data.last)&&data.first>=1&&data.last>=data.first&&data.last<=24*data.seconds&&data.baseline>=.001&&data.baseline<=1
}
function shotOptions(){
 const token=++shotToken
 renderEstimate=0
 const movie=el('motion').value!=='still'
 el('lengthRow').hidden=el('frameRange').hidden=!movie
 el('firstFrame').max=el('lastFrame').max=24*el('seconds').value
 const ortho=!!view.snapshot().orthoHeight
 el('stereo').disabled=ortho
 if(ortho)el('stereo').checked=false
 const stereo=el('stereo').checked
 const annotated=el('annotations').checked
 if(stereo||annotated)el('sequence').checked=true
 el('sequence').disabled=stereo||annotated
 el('baselineRow').hidden=!stereo
 el('exportHint').textContent=annotated?'The ZIP includes data for each image. Flow needs at least two frames per eye. Allow extra disk space.':ortho?'Switch to perspective for stereo.':stereo?'Both eyes are in the ZIP. The preview shows the left eye.':'Camera matrices are included with every render.'
 el('renderView').disabled=!validShot()
 if(!validShot()){
   el('shotEstimate').textContent='Check the frame range and spacing.'
   el('shotSize').textContent=''
   return
 }
 const data=shotData()
 el('shotEstimate').textContent='Estimating…'
 api('/jobs/'+sceneId()+'/render/estimate',data).then(result=>{
   if(token!==shotToken)return
   renderEstimate=result.seconds
   updateEstimates()
 }).catch(()=>{if(token===shotToken)el('shotEstimate').textContent='Estimate unavailable'})
 const size={proof:640,hd:1920,ultra:3840}[data.quality]
 const width=data.ratio>=1?size:2*Math.round(size*data.ratio/2)
 const height=data.ratio<=1?size:2*Math.round(size/data.ratio/2)
 const count=data.last-data.first+1
 el('shotSize').textContent=width+' × '+height+' · '+(count>1?count+' frames · 24 fps':'PNG')+(stereo?' · stereo':'')+' · '+({proof:8,hd:96,ultra:256}[data.quality])+' samples'
 el('shotHint').textContent=movie?'The camera moves through the loaded Blender scene.':'Blender uses the current framing and original lighting.'
 renderLabel()
}
function renderLabel(){
 const movie=el('motion').value!=='still'&&+el('lastFrame').value>+el('firstFrame').value
 el('renderView').textContent=(active?'Queue ':'Render ')+(movie?'MP4 video':'PNG image')+(el('sequence').checked?' + ZIP':'')
}
for(const id of ['motion','finish','sequence','stereo','annotations'])el(id).onchange=shotOptions
for(const id of ['firstFrame','lastFrame','baseline'])el(id).oninput=shotOptions
el('seconds').onchange=()=>{
 el('firstFrame').value=1
 el('lastFrame').value=24*el('seconds').value
 shotOptions()
}
window.addEventListener('resize',()=>{if(panel==='create'&&!el('shotPanel').hidden)shotOptions()})
function sceneId(){return current?.sourceScene?current.settings.source:selected}
el('renderView').onclick=async()=>{
 const button=el('renderView')
 button.disabled=true
 try{
   if(!subject()||mode!=='model'){await chooseOutput(outputType);return}
   const data=shotData()
   const source=sceneId()
   const result=await api('/jobs/'+source+'/render',data)
   pendingOutputs.delete(source)
   close()
   syncJobs(await api('/jobs'))
   controls()
   notify(result.position?'Queued · '+result.position+' ahead':'Rendering in the background')
 }catch(e){fail(e)}finally{button.disabled=false}
}
function downloads(){
 const links=el('links')
 links.replaceChildren()
 for(const [path,label] of Object.entries({'sequence.zip':'Frames + cameras · ZIP','cameras.json':'Camera data · JSON','movie.mp4':'Animation · MP4','render.png':'Blender render · PNG','view.glb':'3D model · GLB','surface-notes.txt':'Surface limitations · TXT','scene.blend':'Blender project · BLEND','Camera/0000.png':'Preview · PNG'})){
   const owner=current?.files.includes(path)?selected:current?.sourceScene?.files.includes(path)?sceneId():null
   if(!owner)continue
   const a=document.createElement('a')
   a.textContent=label
   a.href=file(owner,path)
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
let transition=0
function controls(){
 const scene=current?.sourceScene||current
 const is3d=mode==='model'
 const hasPreview=current?.files.some(f=>['Camera/0000.png','render.png','movie.mp4'].includes(f))
 if(!is3d)el('wild').hidden=true
 for(const id of ['home','sky','ortho','compass'])el(id).hidden=!is3d
 el('still').disabled=!hasPreview
 el('still').querySelector('span').textContent=current?.files.includes('movie.mp4')?'Video':'Preview'
 el('model').disabled=!scene?.files.includes('scene.blend')||scene.state==='Running'
 el('model').setAttribute('aria-pressed',String(is3d))
 el('still').setAttribute('aria-pressed',String(!is3d))
 for(const id of ['shoot','videoBtn']){
   el(id).disabled=el('viewport').classList.contains('loading')
   el(id).title=id==='shoot'?'Create an image':'Create a video'
 }
 document.querySelector('.modes').hidden=!hasPreview||el('model').disabled
 el('go').disabled=false
 el('go').querySelector('span').textContent=active?'Queue 3D scene':'Generate 3D scene'
 el('tools').hidden=!current||['Running','Queued','Cancelled'].includes(current.state)||!scene.files.includes('scene.blend')||mode==='movie'
}
async function display(target){
 if(!current)return
 const ticket=++transition
 const scene=current.sourceScene||current
 const viewport=el('viewport'),movie=el('movie')
 if(!['edit','create','history'].includes(panel))close()
 view.cancel()
 el('progress').hidden=el('empty').hidden=true
 if(target==='model'){
   if(!scene.files.includes('view.glb')){
     const id=sceneId()
     forceView=true
     try{await api('/jobs/'+id+'/view',{});await select(id,false,true)}
     catch(e){forceView=false;throw e}
     return
   }
   viewport.classList.add('loading')
   viewport.hidden=false
   el('shoot').disabled=el('videoBtn').disabled=true
   notify('Loading 3D model…')
   clearTimeout(notifier)
   try{
     const generator=scene.settings?.generator||names(sceneId())
     const v2=['Scene','Object','Material'].some(kind=>catalog[kind]?.includes(generator))
     await view.load(file(sceneId(),'view.glb'),v2)
     if(ticket!==transition)return
     if(current.sourceScene&&!current.cameraRestored){
       view.restoreShot(current.settings.shot)
       current.cameraRestored=true
     }
     await new Promise(requestAnimationFrame)
     if(ticket!==transition)return
     el('notice').hidden=true
     viewport.classList.remove('loading')
     movie.pause()
     movie.hidden=picture.hidden=true
     reveal(viewport)
   }catch(e){
     if(ticket!==transition)return
     viewport.hidden=true
     viewport.classList.remove('loading')
     if(!el('still').disabled&&!current.files.includes('movie.mp4'))await display('render')
     else track({...current,state:'3D unavailable'})
     notify('3D unavailable. Check WebGL or download the GLB.')
     console.error(e)
     return
   }
 }else{
   viewport.classList.remove('loading')
   el('notice').hidden=true
   if(current.files.includes('movie.mp4')){
     target='movie'
     movie.src=file(selected,'movie.mp4')
     movie.hidden=false
     movie.onerror=()=>{
       if(ticket!==transition)return
       notify('Video unavailable. Open the 3D scene or check Downloads.')
     }
   }else{
     const url=file(selected,current.settings?.shot?'render.png':'Camera/0000.png')
     picture.src=url
     await picture.decode()
     if(ticket!==transition)return
     picture.hidden=false
     el('ambient').style.backgroundImage='url("'+url+'")'
     reveal(picture)
   }
   viewport.hidden=true
 }
 mode=target
 if(mode==='render')fit(false)
 controls()
 awake()
}
el('model').onclick=()=>{if(mode!=='model'&&!el('viewport').classList.contains('loading'))display('model').catch(fail)}
el('still').onclick=()=>{if(mode==='model'||el('viewport').classList.contains('loading'))display('render').catch(fail)}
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
async function select(id,restore=false,viewJob=false,startup=false){
 let shown=false
 el("progress").classList.remove("overModel")
 const token=++sequence
 clearTimeout(poll)
 if(!viewJob)forceView=false
 selected=id
 el('notice').hidden=true
 transition++
 el('viewport').classList.remove('loading')
 el('shoot').disabled=el('videoBtn').disabled=true
 const video=el('movie')
 video.onerror=null
 video.pause()
 video.hidden=true
 if(video.hasAttribute('src')){video.removeAttribute('src');video.load()}
 view.cancel()
 el('empty').hidden=el('viewport').hidden=picture.hidden=el('progress').hidden=true
 const refresh=async()=>{
   const [info,job]=await Promise.all([api('/jobs'),api('/jobs/'+id)])
   if(token!==sequence)return
   if(job.settings?.source&&job.state==='Complete'){
     try{job.sourceScene=await api('/jobs/'+job.settings.source)}catch{/* The output can outlive its source. */}
     if(token!==sequence)return
     const shot=job.settings.shot
     if(!startup){
       setShot(shot)
       el('finish').value=shot.quality==='proof'?'hd':shot.quality
     }
   }
   current=job
   syncJobs(info)
   if(restore){
     loadSettings(job.sourceScene?.settings||job.settings||{generator:names(id),seed:Number(id.split('-').at(-1))})
     quality()
     restore=false
   }
   controls()
   if(job.settings?.detail&&job.state==='Complete')el('buildHint').hidden=true
   if(panel==='files')downloads()
   el('title').textContent=title(names(sceneId()))
   el('subtitle').textContent=['Seed '+id.split('-').at(-1),job.settings?.quality?title(job.settings.quality):null].filter(Boolean).join('  ·  ')
   const shot=job.settings?.shot
   if(shot)el('subtitle').textContent=title(shot.motion)+(shot.frames>1?' · '+shot.frames+' frames':'')+' · '+shot.width+' × '+shot.height+' · '+title(shot.quality)
   body.classList.remove('starting')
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
     if(job.state==='Queued'){
       el('elapsed').textContent='Waiting · '+(queued.indexOf(id)+1)+' in line'
       const wait=totalWait([active,...queued.slice(0,queued.indexOf(id))])
       el('eta').textContent=wait==null?'Estimating…':'Starts in ~'+duration(wait)
     }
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
   }else if(startup&&job.sourceScene?.files.includes('view.glb')){
     await display('model')
   }else if(shot&&(job.files.includes('movie.mp4')||job.files.includes('render.png'))){
     await display('render')
   }else if(requested||job.files.includes('view.glb')||!job.files.includes('Camera/0000.png')){
     if(job.files.includes('view.glb')||job.files.includes('scene.blend'))await display('model')
     else track({...job,state:'No model available'})
   }else await display('render')
   if(token!==sequence)return
   if(job.state!=='Complete')pendingOutputs.delete(id)
   if(panel==='create'&&mode==='model'&&job.files.includes('view.glb')){
     await chooseOutput(outputType)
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
 const type=outputType,origin=sequence
 try{
   const job=await api('/jobs',config)
   if(type!=='scene')pendingOutputs.set(job.id,{type,config})
   if(type!=='scene'&&origin===sequence&&!panel)await select(job.id)
   else if(origin!==sequence||panel||job.position>0||current?.state==='Complete'&&mode==='model'){
     syncJobs(await api('/jobs'))
     controls()
     notify(job.position?'Queued · '+job.position+' ahead':'Generating in the background')
   }else await select(job.id)
 }catch(e){el('go').disabled=false;fail(e)}
}
let batchTimer
function batchRange(){
 const first=+el('seed').value,count=+el('batchCount').value,step=+el('batchStep').value
 const last=first+(count-1)*step
 const valid=['seed','batchCount','batchStep'].every(id=>el(id).checkValidity())&&last<2147483648
 el('queueBatch').disabled=!valid
 const label=valid?'Seeds '+Array.from({length:count},(_,i)=>first+i*step).join(', '):'Choose 2–16 scenes and seeds below 2147483648.'
 el('batchRange').textContent=label
 clearTimeout(batchTimer)
 if(!valid||!el('batchOptions').open)return
 const timer=batchTimer=setTimeout(async()=>{
   try{
     const {seconds}=await api('/estimate',configuration())
     if(timer===batchTimer)el('batchRange').textContent=label+' · About '+duration(count*seconds)+' plus queue time'
   }catch{/* Keep the seed list visible without a timing sample. */}
 },200)
}
el('batchOptions').ontoggle=batchRange
el('edit').addEventListener('input',()=>{if(el('batchOptions').open)batchRange()})
el('queueBatch').onclick=async()=>{
 const button=el('queueBatch')
 button.disabled=true
 try{
   const data={recipe:configuration(),count:+el('batchCount').value,step:+el('batchStep').value}
   const batch=await api('/batches',data)
   close()
   el('batchId').replaceChildren(new Option(batch.id,batch.id))
   el('batchHistory').open=true
   if(!current)await select(batch.items[0].attempts[0])
   else{syncJobs(await api('/jobs'));controls()}
   notify(data.count+' scenes queued · See Creations')
 }catch(e){fail(e)}finally{batchRange()}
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
 if(active)return select(active,true,false,true)
 // Keep the most recent output paired with its editable source. Skip orphaned
 // exports on startup, but leave them available in Creations.
 for(const id of jobs){
   if(!['animation','still'].includes(names(id)))return select(id,true,false,true)
   const job=await api('/jobs/'+id)
   if(job.state==='Complete'&&jobs.includes(job.settings?.source)){
     const source=await api('/jobs/'+job.settings.source)
     if(source.files.includes('view.glb'))return select(id,true,false,true)
   }
 }
 el('empty').hidden=false
 toggle('edit')
}
init().catch(fail).finally(()=>body.classList.remove('starting'))
