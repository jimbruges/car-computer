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

let projectionRequested=false,projectionAt=0,projectionVisible=false;
function projectionStatus(result){
  const rect=result?.rect;
  const valid=rect&&['x','y','w','h'].every(key=>Number.isFinite(rect[key]))&&rect.x>=0&&rect.y>=0&&rect.w>0&&rect.h>0&&rect.x+rect.w<=innerWidth&&rect.y+rect.h<=innerHeight;
  projectionVisible=state.page==='navigation'&&state.online&&result?.ok===true&&!!valid;
  document.documentElement.dataset.projection=projectionVisible?'active':'off';
  $('projection-placeholder').hidden=projectionVisible;
  if(projectionVisible){
    const r=rect;
    for(const [key,value] of Object.entries({x:r.x,y:r.y,w:r.w,h:r.h,right:r.x+r.w,bottom:r.y+r.h}))document.documentElement.style.setProperty(`--pip-${key}`,`${value}px`);
    $('projection-note').textContent='Phone projection · select Maps in LIVI before opening this view';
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
    $('projection-note').textContent='Live phone picture with vehicle data · route controls remain in LIVI';
    return;
  }
  if(Date.now()-projectionAt<500)return;
  projectionAt=Date.now();projectionRequested=true;
  const r=$('projection-viewport').getBoundingClientRect();
  native.postMessage(JSON.stringify({op:'place',rect:{x:r.x,y:r.y,w:r.width,h:r.height,canvas_w:innerWidth,canvas_h:innerHeight}}));
}
// This first version is a view. Do not forward touches using the compositor's
// original full-screen coordinate mapping after resizing its video plane.
document.getElementById('projection-viewport').addEventListener('pointerdown',event=>event.preventDefault());
