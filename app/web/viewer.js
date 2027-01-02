import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {Sky} from 'three/addons/objects/Sky.js'

const el=id=>document.getElementById(id)
const V=T.Vector3
const reduce=matchMedia('(prefers-reduced-motion: reduce)')
const scene=new T.Scene(), backdrop=new T.Scene()
const sky=new Sky(), skyCamera=new T.PerspectiveCamera(48,1,.1,20000)
sky.scale.setScalar(8000)
const u=sky.material.uniforms
u.sunPosition.value.set(-.7,.36,-.7).normalize()
u.turbidity.value=4
u.rayleigh.value=1.45
// Blend the lower hemisphere into a cool ground haze below the horizon.
sky.material.fragmentShader=sky.material.fragmentShader.replace(
  'gl_FragColor = vec4( retColor, 1.0 );',
  `vec3 haze = mix(vec3(.025,.055,.065),vec3(.29,.5,.63),smoothstep(-1.,0.,direction.y));
   gl_FragColor = vec4(mix(haze,retColor*.58,smoothstep(-.045,.12,direction.y)),1.);`)
backdrop.add(sky)
const sun=new T.DirectionalLight(0xffead0,2.45)
sun.position.set(-5,8,3)
scene.add(new T.HemisphereLight(0xecf6ff,0xe0c3a7,1.85),sun)
const persp=new T.PerspectiveCamera(48,1,.01,20000)
const ortho=new T.OrthographicCamera(-1,1,1,-1,.01,20000)
let renderer,controls,root,camera=persp,box,center,radius,homePose,animation,frame,loadId=0
let showSky=true
const host=el('viewport')
let tan
function setLens(fov){
  const angle=Number.isFinite(fov)?T.MathUtils.clamp(fov,1,150):48
  tan=Math.tan(T.MathUtils.degToRad(angle/2))
  for(const cam of [persp,skyCamera]){
    cam.fov=angle
    cam.updateProjectionMatrix()
  }
}
setLens(48)

function draw(){
  if(!renderer||host.hidden)return
  cancelAnimationFrame(frame)
  frame=requestAnimationFrame(()=>{
    // Preserve shoreline depth precision while allowing close inspection.
    if(camera===persp){
      const distance=controls.getDistance()
      // Outside the scene, move the near plane up to its bounding sphere so
      // head-on views still resolve thin surfaces such as the TV screen.
      const clearance=frontYaw!==0&&center?camera.position.distanceTo(center)-radius*1.02:0
      const near=Math.max(clearance,radius*.00002,Math.min(radius*.002,distance*.003))
      if(near!==camera.near){camera.near=near;camera.updateProjectionMatrix()}
    }
    skyCamera.quaternion.copy(camera.quaternion)
    renderer.clear()
    if(showSky)renderer.render(backdrop,skyCamera)
    renderer.clearDepth()
    renderer.render(scene,camera)
    el('dial').style.transform='rotate('+(controls.getAzimuthalAngle()-frontYaw)+'rad)'
  })
}
function resize(){
  if(!renderer||!host.clientHeight)return
  const w=host.clientWidth,h=host.clientHeight,a=w/h
  renderer.setSize(w,h,false)
  skyCamera.aspect=persp.aspect=a
  ortho.left=-a*ortho.top
  ortho.right=a*ortho.top
  for(const cam of [persp,ortho,skyCamera])cam.updateProjectionMatrix()
  draw()
}
function stop(){cancelAnimationFrame(animation)}
function setup(){
  renderer=new T.WebGLRenderer({antialias:true,powerPreference:'high-performance'})
  renderer.setPixelRatio(Math.min(2,devicePixelRatio))
  renderer.autoClear=false
  renderer.setClearColor(0x202a29)
  renderer.toneMapping=T.ACESFilmicToneMapping
  host.append(renderer.domElement)
  controls=new OrbitControls(camera,renderer.domElement)
  controls.zoomToCursor=true
  controls.addEventListener('change',draw)
  controls.addEventListener('start',stop)
  new ResizeObserver(resize).observe(host)
  host.addEventListener('dblclick',e=>{
    if(!root||document.body.classList.contains('immersive'))return
    const ray=new T.Raycaster()
    ray.setFromCamera({x:e.clientX/innerWidth*2-1,y:1-e.clientY/innerHeight*2},camera)
    const hit=ray.intersectObject(root,true)[0]
    if(hit)move(hit.point,camera.position.clone(),true)
  })
  resize()
}
function move(target,position,animated,scale){
  stop()
  const from=camera.position.clone(), origin=controls.target.clone()
  const start=performance.now(), zoom=camera.zoom
  function step(now){
    const t=animated&&!reduce.matches?Math.min(1,(now-start)/260):1
    const s=1-(1-t)**4
    camera.position.lerpVectors(from,position,s)
    controls.target.lerpVectors(origin,target,s)
    if(scale){camera.zoom=T.MathUtils.lerp(zoom,scale,s);camera.updateProjectionMatrix()}
    controls.update()
    draw()
    if(t<1)animation=requestAnimationFrame(step)
  }
  step(start)
}
function framing(direction,animated){
  // Project all eight corners, including the depth of the nearest corner.
  const right=new V().crossVectors(camera.up,direction).normalize()
  const up=new V().crossVectors(direction,right)
  let extent=0,distance=0
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const p=new V(x,y,z).sub(center)
    const d=Math.max(Math.abs(p.dot(right))/persp.aspect,Math.abs(p.dot(up)))*1.09
    extent=Math.max(extent,d)
    distance=Math.max(distance,d/tan+p.dot(direction))
  }
  move(center,center.clone().addScaledVector(direction,distance),animated,camera===ortho?ortho.top/extent:1)
}
export function fit(animated=true){
  if(root)framing(camera.position.clone().sub(controls.target).normalize(),animated)
}
export function home(animated=true){
  if(!root)return
  setLens(homePose?.fov)
  if(homePose){
    const {target,position}=homePose
    move(target,position,animated,camera===ortho?ortho.top/(position.distanceTo(target)*tan):1)
  }else framing(new V(.54,.79,1).normalize(),animated)
}
export function projection(){
  if(!root)return
  stop()
  const prev=camera
  camera=prev===persp?ortho:persp
  camera.position.copy(prev.position)
  camera.quaternion.copy(prev.quaternion)
  if(camera===ortho){
    ortho.top=prev.position.distanceTo(controls.target)*tan
    ortho.bottom=-ortho.top
    ortho.zoom=1
  }else{
    persp.position.sub(controls.target).setLength(ortho.top/ortho.zoom/tan).add(controls.target)
  }
  controls.object=camera
  resize()
  controls.update()
  el('ortho').setAttribute('aria-pressed',String(camera===ortho))
}
export function toggleSky(){
  showSky=!showSky
  el('sky').setAttribute('aria-pressed',String(showSky))
  draw()
}
export function zoom(factor){
  if(!root)return
  stop()
  if(camera===ortho){
    camera.zoom=T.MathUtils.clamp(camera.zoom*factor,.03,500)
    camera.updateProjectionMatrix()
  }else camera.position.sub(controls.target).divideScalar(factor).add(controls.target)
  controls.update()
  draw()
}
let drag
// V2 placement/snap.py defines front as Blender +X, preserved by glTF.
let frontYaw=0
const vertical=new V(0,1,0)
function sceneDirection(axis){
  return new V(...axis).applyAxisAngle(vertical,frontYaw).normalize()
}
// The lime gable and door mark the front. A slight tilt keeps the facade visible
// from both sides and distinguishes the roof from the underside.
function houseIcon(name){
  const gable='<path fill="#edf4e6" d="M8 36V18L22 6l14 12v18Z"/>'
  const trim='<path fill="none" stroke="#d4fc91" stroke-width="3.5" d="M5 19 22 4l17 15"/>'
  const door='<path fill="#385552" d="M18 36V23h8v13Z"/><circle fill="#d4fc91" cx="24" cy="30" r="1"/>'
  const windows='<path fill="#476766" d="M11 23h5v6h-5zm17 0h5v6h-5z"/>'
  const face=front=>gable+trim+windows+(front?door:'<path fill="#476766" d="M19 23h6v6h-6z"/>')+
    '<circle cx="22" cy="15" r="2.4" fill="#476766"/>'
  let art
  if(name==='Front'||name==='Back'){
    art=face(name==='Front')
  }else if(name==='Left'||name==='Right'){
    const side='<path fill="#a5bbb6" d="M4 16h25l1 21-26-4Z"/>'+
      '<path fill="#476766" d="M8 21l6 1v6l-6-1zm10 1 6 1v6l-6-1z"/>'+
      '<path fill="#8ab56c" d="M2 17 11 5l25 1-7 14Z"/>'+
      '<g transform="matrix(.4 0 0 1 25 1)">'+face(true)+'</g>'
    art=name==='Left'?side:'<g transform="translate(44 0) scale(-1 1)">'+side+'</g>'
  }else if(name==='Top'){
    art='<path fill="#a5bbb6" d="M7 27h30v10H7Z"/>'+
      '<path fill="#8ab56c" d="M4 6 22 3l18 3v24L22 27 4 30Z"/>'+
      '<path fill="#d4fc91" d="M4 6 22 3v24L4 30Z"/>'+
      '<path stroke="#45645a" fill="none" d="M22 4v23M4 30l18-3 18 3"/>'+
      '<path fill="#385552" d="M18 37v-6h8v6Z"/>'
  }else{
    art='<path fill="#d4fc91" d="M4 14 22 2l18 12v4H4Z"/>'+
      '<path fill="#edf4e6" d="M7 17v-3L22 6l15 8v3Z"/>'+
      '<path fill="#385552" d="M18 17v-6h8v6Z"/>'+
      '<path fill="#91a8a5" d="M7 17h30v20H7Z"/>'+
      '<path fill="#476766" d="M10 20h24v14H10Z"/>'+
      '<path stroke="#91a8a5" d="M16 20v14m6-14v14m6-14v14"/>'
  }
  return '<svg viewBox="0 0 44 40" aria-hidden="true" stroke-linejoin="round" stroke-linecap="round">'+art+'</svg>'
}
for(const [name,axis] of Object.entries({Top:[0,1,.0001],Bottom:[0,-1,.0001],Left:[-1,0,0],Right:[1,0,0],Front:[0,0,1],Back:[0,0,-1]})){
  const face=document.createElement('button')
  face.innerHTML=houseIcon(name)+'<span>'+name+'</span>'
  face.onclick=()=>{if(root)framing(sceneDirection(axis),false)}
  el('faces').append(face)
}
const widget=el('home')
widget.onpointerdown=e=>{
  widget.focus({preventScroll:true})
  if(!root||drag)return
  stop()
  widget.setPointerCapture(e.pointerId)
  drag={x:e.clientX,y:e.clientY,id:e.pointerId,dir:new T.Spherical().setFromVector3(camera.position.clone().sub(controls.target)),moved:false}
}
widget.onpointermove=e=>{
  if(!drag||drag.id!==e.pointerId)return
  const x=e.clientX-drag.x,y=e.clientY-drag.y
  if(Math.hypot(x,y)<3&&!drag.moved)return
  drag.moved=true
  const dir=drag.dir.clone()
  dir.theta-=x*.016
  dir.phi-=y*.016
  camera.position.setFromSpherical(dir.makeSafe()).add(controls.target)
  controls.update()
}
widget.onpointerup=e=>{
  if(drag?.id!==e.pointerId)return
  if(!drag.moved)home()
  drag=null
}
widget.onlostpointercapture=()=>drag=null
widget.onclick=e=>{if(e.detail===0)home(false)}

function release(group){
  const resources=new Set()
  group.traverse(o=>{
    if(o.isInstancedMesh)o.dispose()
    if(!o.isMesh)return
    resources.add(o.geometry)
    for(const m of [].concat(o.material)){
      resources.add(m)
      for(const t of Object.values(m))if(t?.isTexture)resources.add(t)
    }
  })
  for(const r of resources)r.dispose()
}
function batchTrees(group){
  group.updateMatrixWorld(true)
  const sets=new Map()
  group.traverse(o=>{
    if(!o.isMesh||o.isInstancedMesh||!(/^Fir/.test(o.name)||/^Fir/.test(o.parent.name)))return
    if(!sets.has(o.geometry))sets.set(o.geometry,[])
    sets.get(o.geometry).push(o)
  })
  for(const [geo,items] of sets){
    if(items.length<2)continue
    const batch=new T.InstancedMesh(geo,items[0].material,items.length)
    items.forEach((o,i)=>{batch.setMatrixAt(i,o.matrixWorld);o.removeFromParent()})
    group.add(batch)
  }
}
let subjects=[],subjectIndex=0
export function wildlife(animated){
  if(!subjects.length)return
  const obj=subjects[subjectIndex++%subjects.length]
  const point=new T.Box3().setFromObject(obj).getCenter(new V())
  const offset=new V(3,2.4,5).applyQuaternion(obj.getWorldQuaternion(new T.Quaternion()))
  move(point,point.clone().add(offset),animated,camera===ortho?ortho.top/3:1)
  return obj.name.startsWith('Bird')?'Flight group':'Grazing herd'
}
export function cancel(){loadId++;stop()}
export async function load(url,v2=false){
  if(!renderer)setup()
  resize()
  if(root?.userData.url===url){el('wild').hidden=!subjects.length;draw();return}
  const ticket=++loadId
  const gltf=await new GLTFLoader().loadAsync(url)
  if(ticket!==loadId){release(gltf.scene);return}
  if(root){scene.remove(root);release(root)}
  frontYaw=v2?Math.PI/2:0
  root=gltf.scene
  root.userData.url=url
  // glTF's implicit material is fully metallic. Color-only meshes need diffuse light.
  root.traverse(o=>{
    if(!o.isMesh)return
    for(const material of [].concat(o.material)){
      if(gltf.parser.associations.get(material)?.materials===undefined){
        material.metalness=0
        material.side=T.DoubleSide
      }
    }
  })
  batchTrees(root)
  scene.add(root)
  root.updateMatrixWorld(true)
  subjects=['Grazer','Bird'].map(prefix=>root.children.find(o=>o.name.startsWith(prefix))).filter(Boolean)
  subjectIndex=0
  el('wild').hidden=!subjects.length
  const terrain=root.getObjectByName('Terrain')
  box=new T.Box3().setFromObject(terrain||root)
  if(box.isEmpty())throw Error('This model contains no visible meshes.')
  center=box.getCenter(new V())
  radius=box.getSize(new V()).length()/2
  controls.maxDistance=radius*20
  controls.minDistance=radius*.0001
  controls.minZoom=.03
  controls.maxZoom=500
  for(const cam of [persp,ortho]){
    cam.near=Math.max(radius*.00002,.0001)
    cam.far=radius*60
    cam.updateProjectionMatrix()
  }
  const saved=gltf.cameras[0]
  homePose=null
  if(saved){
    const position=saved.getWorldPosition(new V())
    const target=position.clone().addScaledVector(saved.getWorldDirection(new V()),Math.max(radius*.02,position.distanceTo(center)))
    homePose={position,target,fov:saved.fov}
  }
  setLens(homePose?.fov)
  controls.object=camera=persp
  el('ortho').setAttribute('aria-pressed','false')
  el('sky').setAttribute('aria-pressed',String(showSky))
  if(terrain)framing(new V(.46,.76,1).normalize(),false)
  else home(false)
}

export function snapshot(){
  stop()
  return {
    position:camera.position.toArray(),target:controls.target.toArray(),
    up:new V(0,1,0).applyQuaternion(camera.quaternion).toArray(),
    ratio:host.clientWidth/host.clientHeight,fov:persp.getEffectiveFOV(),
    orthoHeight:camera===ortho?2*ortho.top/ortho.zoom:0
  }
}

export function restoreShot(shot){
  stop()
  setLens(shot.fov)
  camera=shot.orthoHeight?ortho:persp
  controls.object=camera
  if(camera===ortho){
    ortho.top=shot.orthoHeight/2
    ortho.bottom=-ortho.top
    ortho.zoom=1
  }
  camera.position.fromArray(shot.position)
  controls.target.fromArray(shot.target)
  el('ortho').setAttribute('aria-pressed',String(camera===ortho))
  resize()
  controls.update()
  draw()
}
