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
