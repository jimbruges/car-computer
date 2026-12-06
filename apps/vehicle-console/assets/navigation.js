'use strict';
let navigationSaving=false, navigationImage='', navigationImageFailed=false;
function renderNavigation(data){
  const livi=data?.livi,nav=livi?.navigation;
  const enabled=livi?.navigation_enabled!==false;
  const visible=state.online&&livi?.available&&enabled&&nav?.active===true&&!data.sources?.host;
  $('navigation-strip').hidden=!visible;
  $('connection').hidden=!!visible&&!data.sources?.host;
  document.querySelector('footer').hidden=!!visible;
  const toggle=$('navigation-toggle');
  toggle.setAttribute('aria-pressed',String(enabled));
  toggle.textContent=enabled?'Directions: on':'Directions: off';
  toggle.disabled=!state.online||navigationSaving;
  $('navigation-status').textContent=!state.online||!livi?.available?'LIVI navigation unavailable':
    nav?.status==='disconnected'?'Connect Android Auto and start a route':
    nav?.active?'Route guidance available from '+(nav.source==='carplay'?'CarPlay':'Android Auto'):
    'Start a route on the phone to show directions';
  $('navigation-instruction').textContent=visible?(nav.instruction||'Route guidance'):'';
  $('navigation-road').textContent=visible?(nav.after_road||nav.road||nav.destination||'Waiting for the next turn'):'';
  $('navigation-distance').textContent=visible?(nav.distance||''):'';
  $('navigation-arrival').textContent=visible?[nav.eta?`ETA ${nav.eta}`:nav.time_left,nav.remaining].filter(Boolean).join(' · '):'';
  const image=visible?nav.image||'':'';
  if(image!==navigationImage){navigationImage=image;navigationImageFailed=false;if(image)$('navigation-image').src=image;else $('navigation-image').removeAttribute('src');}
  $('navigation-image').hidden=!image||navigationImageFailed;
}
document.getElementById('navigation-image').addEventListener('error',()=>{navigationImageFailed=true;document.getElementById('navigation-image').hidden=true;});
document.getElementById('navigation-toggle').addEventListener('click',async()=>{
  if(navigationSaving)return;
  navigationSaving=true;renderNavigation(state.data);
  try{
    const enabled=state.data?.livi?.navigation_enabled===false;
    await requestAction('navigation_display',{enabled});
    if(state.data?.livi)state.data.livi.navigation_enabled=enabled;
  }catch(error){toast(error.message);}
  finally{navigationSaving=false;renderNavigation(state.data);}
});

let projectionRequested=false,projectionAt=0,projectionVisible=false,projectionRect=null;
const projectionTouches=new Map();
function cancelProjectionTouches(){
  if(!projectionTouches.size)return;
  projectionTouches.clear();
  window.webkit?.messageHandlers?.vehicleProjection?.postMessage(JSON.stringify({op:'touch_cancel'}));
}
function projectionStatus(result){
  const rect=result?.rect;
  const valid=rect&&['x','y','w','h'].every(key=>Number.isFinite(rect[key]))&&rect.x>=0&&rect.y>=0&&rect.w>0&&rect.h>0&&rect.x+rect.w<=innerWidth&&rect.y+rect.h<=innerHeight;
  projectionVisible=state.page==='navigation'&&state.online&&result?.ok===true&&!!valid;
  if(!projectionVisible||JSON.stringify(projectionRect)!==JSON.stringify(rect))cancelProjectionTouches();
  projectionRect=projectionVisible?rect:null;
  document.documentElement.dataset.projection=projectionVisible?'active':'off';
  $('projection-placeholder').hidden=projectionVisible;
  if(projectionVisible){
    const r=rect;
    for(const [key,value] of Object.entries({x:r.x,y:r.y,w:r.w,h:r.h,right:r.x+r.w,bottom:r.y+r.h}))document.documentElement.style.setProperty(`--pip-${key}`,`${value}px`);
    $('projection-note').textContent='Touch the map to pan, zoom and select · choose Maps on your phone projection';
  }
}
function renderProjection(data){
  const native=window.webkit?.messageHandlers?.vehicleProjection;
  const livi=data?.livi;
  const wanted=state.page==='navigation'&&state.online&&livi?.available&&livi?.projection_ready&&livi?.projection_video&&native;
  const speed=data?.signals?.speedKph,rpm=data?.signals?.rpm,g=data?.motion?.relative_g;
  $('projection-speed').textContent=state.online&&speed?.fresh?format(speed.value):'--';
  $('projection-rpm').textContent=state.online&&rpm?.fresh?format(rpm.value):'--';
  $('projection-g').textContent=state.online&&data?.motion?.fresh&&g?format(Math.hypot(g[0],g[1]),2):'--';
  if(!wanted){
    if(projectionRequested)native?.postMessage(JSON.stringify({op:'stop'}));
    projectionRequested=false;projectionStatus({ok:false});
    $('projection-placeholder').textContent=!state.online?'Vehicle Console is reconnecting':!native?'Open on the UNO Q display for live projection':!livi?.projection_ready?'Live view is unavailable; restart the updated LIVI display service':'Connect Android Auto and select Maps';
    $('projection-note').textContent='Live phone picture and map controls with vehicle data';
    return;
  }
  if(Date.now()-projectionAt<500)return;
  projectionAt=Date.now();projectionRequested=true;
  const r=$('projection-viewport').getBoundingClientRect();
  native.postMessage(JSON.stringify({op:'place',rect:{x:r.x,y:r.y,w:r.width,h:r.height,canvas_w:innerWidth,canvas_h:innerHeight}}));
}
// The compositor classifies this independent window as a dialog. WebKit owns
// its touches even where the video is visible through transparent pixels.
const projectionViewport=document.getElementById('projection-viewport');
function projectionContact(key,phase,x,y){
  const native=window.webkit?.messageHandlers?.vehicleProjection;
  if(!native||!projectionVisible||state.page!=='navigation'||!state.online)return false;
  let point=projectionTouches.get(key);
  if(phase==='down'){
    const r=projectionRect;
    if(point||!r||x<r.x||y<r.y||x>r.x+r.w||y>r.y+r.h)return false;
    const used=new Set([...projectionTouches.values()].map(p=>p.id));
    const id=Array.from({length:32},(_,i)=>i).find(i=>!used.has(i));
    if(id===undefined)return false;
    point={id};projectionTouches.set(key,point);
  }
  if(!point)return false;
  Object.assign(point,{phase,x:x/innerWidth,y:y/innerHeight});
  return true;
}
function sendProjectionTouches(){
  if(!projectionTouches.size)return;
  const points=[...projectionTouches.values()].map(p=>({...p}));
  window.webkit.messageHandlers.vehicleProjection.postMessage(JSON.stringify({op:'touch',points}));
  for(const [key,point] of projectionTouches){
    if(['up','cancel'].includes(point.phase))projectionTouches.delete(key);
    else point.phase='move';
  }
}
for(const [type,phase] of Object.entries({touchstart:'down',touchmove:'move',touchend:'up',touchcancel:'cancel'})){
  document.addEventListener(type,event=>{
    if(phase==='down'&&!projectionViewport.contains(event.target))return;
    let changed=false;
    for(const t of event.changedTouches)changed=projectionContact(`touch-${t.identifier}`,phase,t.clientX,t.clientY)||changed;
    if(changed){event.preventDefault();sendProjectionTouches();}
  },{passive:false});
}
projectionViewport.addEventListener('pointerdown',event=>{
  if(event.pointerType==='touch'||event.button!==0)return;
  if(projectionContact(`pointer-${event.pointerId}`,'down',event.clientX,event.clientY)){
    event.preventDefault();projectionViewport.setPointerCapture(event.pointerId);sendProjectionTouches();
  }
});
for(const [type,phase] of Object.entries({pointermove:'move',pointerup:'up',pointercancel:'cancel'})){
  projectionViewport.addEventListener(type,event=>{
    if(event.pointerType==='touch')return;
    if(projectionContact(`pointer-${event.pointerId}`,phase,event.clientX,event.clientY)){
      event.preventDefault();sendProjectionTouches();
      if(phase!=='move'&&projectionViewport.hasPointerCapture(event.pointerId))projectionViewport.releasePointerCapture(event.pointerId);
    }
  });
}
projectionViewport.addEventListener('lostpointercapture',event=>{
  const key=`pointer-${event.pointerId}`,point=projectionTouches.get(key);
  if(point){point.phase='cancel';sendProjectionTouches();}
});
window.addEventListener('blur',cancelProjectionTouches);
document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelProjectionTouches();});
