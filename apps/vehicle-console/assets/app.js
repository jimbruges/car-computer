'use strict';
const $ = id => document.getElementById(id);
function savedTheme(){try{return localStorage.getItem('vehicle-theme');}catch{return null;}}
const previousTheme=savedTheme();
const state = {token:null, data:null, page:'vehicle', setting:'obd', theme:consoleTheme(previousTheme)?previousTheme:DEFAULT_CONSOLE_THEME, online:false, themeOverride:false};
function showTheme(){
  if(!consoleTheme(state.theme))state.theme=DEFAULT_CONSOLE_THEME;
  document.documentElement.dataset.theme=state.theme;document.getElementById('page-title').textContent=pageTitle(state.page);document.getElementById('footer-mode').textContent=state.theme==='renaultsport'?'R.S. MONITOR':'LOCAL DATA';
  const chosen=consoleTheme(state.theme);
  $('theme-current').textContent=`${chosen.name} · ${chosen.detail}`;
  document.querySelectorAll('[data-theme-option]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.themeOption===state.theme));button.disabled=themeSaving;});
  updateClock();
  drawPlot();
}
let themeSaving=false,themeInitialized=false;
showTheme();
$('theme').addEventListener('click',()=>{$('theme-dialog').hidden=false;document.querySelector('#theme-dialog [aria-pressed="true"]')?.focus();});
$('theme-close').addEventListener('click',()=>{$('theme-dialog').hidden=true;$('theme').focus();});
function themeCards(container){
  CONSOLE_THEMES.forEach(theme=>{
    const button=document.createElement('button');button.type='button';button.className='theme-option';button.dataset.themeOption=theme.id;
    const preview=document.createElement('span');preview.className='theme-swatch';preview.setAttribute('aria-hidden','true');
    theme.swatch.forEach(colour=>{const chip=document.createElement('span');chip.style.backgroundColor=colour;preview.append(chip);});
    const name=document.createElement('span');name.className='theme-name';name.textContent=theme.name;
    const detail=document.createElement('small');detail.textContent=theme.detail;
    button.append(preview,name,detail);button.addEventListener('click',()=>selectTheme(theme.id));container.append(button);
  });
}
themeCards($('theme-options'));themeCards($('theme-dialog-options'));showTheme();
async function selectTheme(id){
  if(!consoleTheme(id)||themeSaving)return;
  themeSaving=true;state.theme=id;
  try{localStorage.setItem('vehicle-theme',id);}catch{}
  showTheme();$('theme-save-status').textContent='Saving appearance…';
  try{await requestAction('appearance',{theme:id});$('theme-save-status').textContent='Appearance saved on this board.';}
  catch(error){$('theme-save-status').textContent='Colour set for this window. Reconnect and choose it again to save.';toast(error.message);}
  finally{themeSaving=false;showTheme();}
}
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6000);}
function pageTitle(page){return page==='race'&&state.theme==='renaultsport'?'R.S. Monitor':{vehicle:'Vehicle',race:'Race Monitor',diagnostics:'Diagnostics',navigation:'Navigation',settings:'Settings'}[page];}
function setPage(page){
  if(page==='recordings'){page='diagnostics';setDiagnosticTab('recordings');}
  cancelReadingHold();state.page=page;document.body.dataset.page=page;
  ['vehicle','race','diagnostics','navigation','settings'].forEach(name=>{
    $(name).hidden=name!==page;
    document.querySelector(`button[data-page="${name}"]`).setAttribute('aria-current',name===page?'page':'false');
  });
  $('page-title').textContent=pageTitle(page);
  if(page==='race'){drawPlot();raceViewLease();}
  renderNavigation(state.data);renderProjection(state.data);renderReadings(state.data);
}
document.querySelectorAll('button[data-page]').forEach(button=>button.addEventListener('click',()=>setPage(button.dataset.page)));
async function requestAction(name,payload={}){
  if(!state.token)throw Error('Console is reconnecting. Try again shortly.');
  const response=await fetch(`/api/actions/${name}`,{method:'POST',headers:{'Content-Type':'application/json','X-Vehicle-Token':state.token},body:JSON.stringify(payload)});
  const result=await response.json();if(!response.ok)throw Error(result.error||'Action unavailable');return result;
}
document.querySelectorAll('[data-action]').forEach(button=>button.addEventListener('click',async()=>{
  button.disabled=true;try{await requestAction(button.dataset.action);if(button.dataset.action==='scan')toast('Reading standard engine fault codes…');}catch(error){toast(error.message);}finally{button.disabled=false;}
}));
$('return').addEventListener('click',async()=>{
  if(window.webkit?.messageHandlers?.vehicleWindow){window.webkit.messageHandlers.vehicleWindow.postMessage('return');return;}
  try{await requestAction('projection');toast('LIVI projection selected. Close this browser window to return to it.');}catch(error){toast(error.message);}
});
const axisNames={1:'+X',2:'+Y',3:'+Z','-1':'−X','-2':'−Y','-3':'−Z'};
['settings-axes'].forEach(id=>{
  ['forward','left','up'].forEach((name,index)=>{const select=$(id).elements[name];Object.entries(axisNames).forEach(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;select.append(option);});select.value=String(index+1);});
  $(id).addEventListener('submit',async event=>{event.preventDefault();try{await requestAction('axes',{axes:['forward','left','up'].map(name=>Number($(id).elements[name].value))});toast('Mounting saved. Calibrate while stationary.');}catch(error){toast(error.message);}});
});
function format(value,digits=0){return Number.isFinite(value)?value.toFixed(digits):'--';}
function drawPlot(){drawGPlot($('gplot'));if($('race-gplot'))drawGPlot($('race-gplot'));}
function drawGPlot(canvas){
  const ctx=canvas.getContext('2d');if(!ctx)return;
  const css=getComputedStyle(document.documentElement),ink=css.getPropertyValue('--ink').trim(),line=css.getPropertyValue('--line').trim();
  ctx.clearRect(0,0,canvas.width,canvas.height);const cx=250,cy=210,scale=165;
  ctx.strokeStyle=line;ctx.lineWidth=1;
  if(state.theme==='renaultsport'){
    ctx.fillStyle=line;for(let x=-10;x<=10;x++)for(let y=-10;y<=10;y++)ctx.fillRect(cx+x*scale/10-1,cy+y*scale/10-1,2,2);
    ctx.strokeRect(cx-scale,cy-scale,scale*2,scale*2);
  }else [.5,1].forEach(g=>{ctx.beginPath();ctx.arc(cx,cy,g*scale,0,Math.PI*2);ctx.stroke();});ctx.beginPath();ctx.moveTo(cx-scale,cy);ctx.lineTo(cx+scale,cy);ctx.moveTo(cx,cy-scale);ctx.lineTo(cx,cy+scale);ctx.stroke();
  ctx.fillStyle=ink;ctx.font=state.theme==='renaultsport'?'20px \"Vehicle LCD Matrix\"':'16px monospace';ctx.textAlign='center';ctx.fillText('FORWARD',cx,24);ctx.fillText('BRAKING',cx,409);ctx.fillText('LEFT',28,cy);ctx.fillText('RIGHT',472,cy);
  const tripG=state.data?.trip?.g;
  const forward=tripG?.forward,left=tripG?.left;
  const clamp=value=>Math.max(-1.1,Math.min(1.1,value));
  if(forward?.samples&&left?.samples){
    ctx.strokeStyle=ink;ctx.lineWidth=2;ctx.setLineDash([8,5]);
    const x0=cx-clamp(left.max)*scale,x1=cx-clamp(left.min)*scale;
    const y0=cy-clamp(forward.max)*scale,y1=cy-clamp(forward.min)*scale;
    ctx.strokeRect(x0,y0,Math.max(3,x1-x0),Math.max(3,y1-y0));
    if(Number.isFinite(forward.average)&&Number.isFinite(left.average)){
      const x=cx-clamp(left.average)*scale,y=cy-clamp(forward.average)*scale;
      ctx.setLineDash([2,5]);ctx.beginPath();ctx.moveTo(cx-scale,y);ctx.lineTo(cx+scale,y);ctx.moveTo(x,cy-scale);ctx.lineTo(x,cy+scale);ctx.stroke();
      ctx.setLineDash([]);ctx.strokeRect(x-6,y-6,12,12);
    }
    ctx.setLineDash([]);
  }
  const motion=state.data?.motion;if(!motion?.fresh)return;
  const trace=motion.trace||[];ctx.strokeStyle=ink;ctx.globalAlpha=.45;ctx.lineWidth=2;ctx.beginPath();trace.forEach((p,i)=>{const x=cx-Math.max(-1.1,Math.min(1.1,p.left))*scale,y=cy-Math.max(-1.1,Math.min(1.1,p.forward))*scale;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();ctx.globalAlpha=1;
  const g=motion.relative_g||motion.mapped_raw_g;
  if(g){const x=cx-Math.max(-1.1,Math.min(1.1,g[1]))*scale,y=cy-Math.max(-1.1,Math.min(1.1,g[0]))*scale;if(state.theme==='renaultsport'){ctx.fillRect(x-7,y-7,14,14);}else{ctx.beginPath();ctx.arc(x,y,7,0,Math.PI*2);ctx.fill();}}
}
function replaceChildren(element,children){element.replaceChildren(...children);}
let savedAxesKey='';
function render(data){
  state.data=data;state.online=true;
  const catalog=new Map((data.readings?.catalog||[]).map(item=>[item.id,item]));
  if(data.vehicle?.catalog)data.vehicle.catalog=data.vehicle.catalog.map(item=>({...catalog.get(item.id),...item}));
  if(data.race_instruments?.catalog_source==='vehicle')data.race_instruments.catalog=data.vehicle.catalog;
  if(!state.themeOverride&&!themeSaving){
    if(data.appearance?.saved&&consoleTheme(data.appearance.theme)){
      if(state.theme!==data.appearance.theme){state.theme=data.appearance.theme;showTheme();}
    }
    else if(!themeInitialized&&consoleTheme(previousTheme)){selectTheme(previousTheme);}
  }
  themeInitialized=true;
  $('connection').textContent=data.sources.host||'Vehicle service connected';
  renderVehicle(data);
  document.querySelectorAll('[data-signal]').forEach(element=>{const name=element.dataset.signal,signal=data.signals[name];element.textContent=signalText(name,signal?.fresh?signal.value:null);const source=document.querySelector(`[data-source="${name}"]`);source.textContent=signal?.fresh?`${signal.source==='mcu-can'?'MCU CAN':'Bluetooth OBD'} · ${format(signal.age_ms/1000,1)} s`:data.vehicle?.catalog?.find(i=>i.id===name)?.status||'Unavailable';});
  const m=data.motion,g=m.relative_g||m.mapped_raw_g;
  $('forward').textContent=format(g?.[0],2);$('left').textContent=format(g?.[1],2);$('up').textContent=format(g?.[2],2);
  $('motion-mode').textContent=!m.fresh?'Waiting for fresh sensor readings':m.calibration?'CALIBRATED · gravity removed':'RAW · includes gravity · calibrate at rest';
  $('motion-status').textContent=m.fresh?`Movement · ${format(m.rate_hz,1)} Hz · gaps ${m.gaps}${m.clipped?' · SENSOR LIMIT':''}`:data.sources.motion||'Motion readings expired';
  $('calibration-status').textContent=m.calibrating?'Calibrating… keep the vehicle and sensor stationary':m.calibration_error|| (m.calibration?'Stationary calibration saved':'Calibrate at rest to remove gravity');
  document.querySelectorAll('[data-action="calibrate"]').forEach(button=>button.disabled=!m.fresh||!!data.recording.active||m.calibrating);
  $('record').dataset.action=data.recording.active?'record_stop':'record_start';$('record').textContent=data.recording.active?'Stop recording':'Record motion';$('record').disabled=!data.recording.active&&(!m.fresh||!m.calibration||m.calibrating);
  document.querySelector('#recordings [data-action="record_stop"]').disabled=!data.recording.active;
  $('record-status').textContent=data.recording.active?`Recording · ${data.recording.count} samples · peak ${format(data.recording.peak_g,2)} g`:'No active recording';
  const axesKey=JSON.stringify(m.axes);
  ['settings-axes'].forEach(id=>{if(savedAxesKey!==axesKey)['forward','left','up'].forEach((name,index)=>{$(id).elements[name].value=String(m.axes[index]);});$(id).querySelector('button[type="submit"]').disabled=!state.online||!!data.recording.active;$(id).querySelectorAll('select').forEach(select=>select.disabled=!state.online||!!data.recording.active);});
  savedAxesKey=axesKey;
  $('footer-sources').textContent=`OBD ${Object.values(data.signals).some(s=>s.source==='bluetooth-obd')?'OK':'--'} / MCU ${m.fresh?'OK':'--'} / LIVI ${data.livi.available?'OK':'--'}`;
  renderDiagnostics(data.diagnostics);renderSaved();renderSettings(data);renderRace(data);renderTrip(data);renderFeedback(data);renderNavigation(data);renderProjection(data);renderReadings(data);syncPickers();if(state.page==='race')drawPlot();
}
function offline(){cancelReadingHold();state.online=false;state.token=null;$('connection').textContent='Console disconnected. Reconnecting…';document.querySelectorAll('[data-signal]').forEach(el=>el.textContent='--');document.querySelectorAll('[data-source]').forEach(el=>el.textContent='Unavailable');$('forward').textContent='--';$('left').textContent='--';$('up').textContent='--';$('motion-mode').textContent='Motion connection lost';$('motion-status').textContent='Motion connection lost';$('footer-sources').textContent='OFFLINE';$('trip-reset').disabled=true;$('trip-confirm').disabled=true;if(state.data)state.data.motion.fresh=false;renderNavigation(state.data);renderProjection(state.data);renderReadings(state.data);drawPlot();document.querySelectorAll('[data-action]').forEach(button=>button.disabled=true);if(state.data){renderSettings(state.data);renderTrip({...state.data,signals:{}});renderRace({...state.data,signals:{},race:{...state.data.race,speed_kph:null,rpm:null,shift:false}});}}
async function poll(){try{if(!state.token){const session=await fetch('/api/session',{signal:AbortSignal.timeout(2000)});if(!session.ok)throw Error();state.token=(await session.json()).token;}const response=await fetch('/api/state',{signal:AbortSignal.timeout(2000)});if(!response.ok)throw Error();render(await response.json());}catch{offline();renderFeedback(state.data);}finally{setTimeout(poll,state.online?200:1000);}}
function updateClock(){$('clock').textContent=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',...((state.theme.startsWith('renault-')||state.theme==='renaultsport')?{hour12:false}:{})});}
setInterval(updateClock,1000);
poll();

function setSetting(name){
  state.setting=name;
  document.querySelectorAll('[data-setting-panel]').forEach(panel=>panel.hidden=panel.dataset.settingPanel!==name);
  document.querySelectorAll('[data-setting]').forEach(button=>button.setAttribute('aria-current',button.dataset.setting===name?'page':'false'));
}
document.querySelectorAll('[data-setting]').forEach(button=>button.addEventListener('click',()=>setSetting(button.dataset.setting)));
let settingsRequest=false, lastDeviceJob='', outputKey='', deviceKeys={};
async function deviceAction(name,payload={}){
  settingsRequest=true;if(state.data)renderSettings(state.data);
  try{
    const result=await requestAction(name,payload);
    if(result.status==='running'&&state.data?.settings){state.data.settings.job={...result,operation:name,prompt:null,message:'Working…'};}
    return result;
  }catch(error){toast(error.message);}finally{settingsRequest=false;if(state.data)renderSettings(state.data);}
}
document.querySelectorAll('[data-device-scan]').forEach(button=>button.addEventListener('click',()=>deviceAction('device_scan')));
document.querySelectorAll('[data-device-cancel]').forEach(button=>button.addEventListener('click',()=>deviceAction('device_cancel',{id:state.data?.settings?.job?.id})));
$('pairing-accept').addEventListener('click',()=>deviceAction('device_confirm',{id:state.data?.settings?.job?.id,accepted:true}));
$('pairing-decline').addEventListener('click',()=>deviceAction('device_confirm',{id:state.data?.settings?.job?.id,accepted:false}));
$('obd-reconnect').addEventListener('click',()=>deviceAction('obd_reconnect'));
$('obd-disconnect').addEventListener('click',()=>deviceAction('device_disconnect',{address:state.data?.settings?.obd?.address,purpose:'obd'}));
let forgetDevice=null;
function showForgetDevice(device,purpose){
  forgetDevice={address:device.address,purpose};$('forget-name').textContent=`${device.name} · ${device.address}`;
  $('forget-confirm').disabled=!state.online||settingsRequest||state.data?.settings?.job?.status==='running';
  $('forget-dialog').hidden=false;$('forget-cancel').focus();
}
$('forget-cancel').addEventListener('click',()=>{$('forget-dialog').hidden=true;forgetDevice=null;});
$('forget-confirm').addEventListener('click',()=>{if(!forgetDevice)return;const chosen=forgetDevice;forgetDevice=null;$('forget-dialog').hidden=true;deviceAction('device_forget',chosen);});
for(let i=1;i<=30;i++){const option=document.createElement('option');option.value=i;option.textContent=i;$('obd-options').elements.channel.append(option);}
$('obd-options').addEventListener('submit',event=>{event.preventDefault();deviceAction('obd_select',{address:state.data?.settings?.obd?.address,channel:Number($('obd-options').elements.channel.value)});});
$('audio-output').addEventListener('submit',event=>{event.preventDefault();deviceAction('audio_select',{id:$('audio-output').elements.output.value});});
$('audio-test').addEventListener('click',()=>deviceAction('audio_test',{id:state.data?.settings?.audio?.selected||''}));
$('audio-speakers').addEventListener('click',()=>deviceAction('audio_speakers',{enabled:state.data?.settings?.audio?.speakers_enabled===false}));
$('audio-volume').addEventListener('input',()=>{$('audio-volume-value').textContent=`${$('audio-volume').value}%`;});
$('audio-volume').addEventListener('change',()=>deviceAction('audio_volume',{id:state.data?.settings?.audio?.selected||'',volume:Number($('audio-volume').value)}));
function renderDeviceList(kind,devices,selected,busy,available,enabled=true){
  const filtered=devices.filter(d=>!d.phone&&(d.named||d.paired||d.serial||d.audio)&&(!d.low_energy||d.named)&&(kind==='obd'?!d.audio:d.audio||!d.serial));
  const key=JSON.stringify([filtered,selected,busy,available,enabled]);if(deviceKeys[kind]===key)return;deviceKeys[kind]=key;
  const rows=filtered.map(device=>{
    const row=document.createElement('div');row.className='device-row';
    const label=document.createElement('p');label.textContent=device.name;
    const paused=kind==='obd'?device.address===selected&&!enabled:device.audio_paused;
    const info=document.createElement('small');info.textContent=`${device.address} · ${device.connected?'Connected':device.paired?'Paired':'Not paired'}${device.address===selected?' · Selected':''}${paused?' · Reconnect paused':''}${device.serial?' · Serial':''}${device.audio?' · A2DP':''}${device.low_energy?' · BLE driver required':''}`;label.append(info);
    const button=document.createElement('button');button.textContent=device.low_energy?'Unsupported':device.paired?(kind==='obd'?'Use for OBD':'Connect & use'):'Pair';button.disabled=busy||!available||device.low_energy||(kind==='obd'&&device.address===selected&&enabled);
    button.addEventListener('click',()=>{
      if(kind==='obd'&&device.paired){deviceAction('obd_select',{address:device.address,channel:1});}
      else{deviceAction('device_pair',{address:device.address,pin:kind==='obd'?$('obd-options').elements.pin.value:$('audio-pin').value,purpose:kind});}
    });
    const controls=document.createElement('div');controls.className='device-controls';controls.append(button);
    if(device.paired&&!device.low_energy){
      const disconnect=document.createElement('button');disconnect.textContent='Disconnect';disconnect.dataset.deviceDisconnect=device.address;disconnect.disabled=busy||!available||paused;
      disconnect.addEventListener('click',()=>deviceAction('device_disconnect',{address:device.address,purpose:kind}));
      const forget=document.createElement('button');forget.textContent='Forget…';forget.dataset.deviceForget=device.address;forget.disabled=busy||!available;forget.addEventListener('click',()=>showForgetDevice(device,kind));
      controls.append(disconnect,forget);
    }
    row.append(label,controls);return row;
  });
  if(!rows.length){const p=document.createElement('p');p.className='note';p.textContent=available?'No suitable devices found yet. Check power/pairing mode and search.':'Bluetooth unavailable. Check the vehicle service.';rows.push(p);}
  replaceChildren($(`${kind}-devices`),rows);
}
function renderSettings(data){
  const s=data.settings||{},bt=s.bluetooth||{},obd=s.obd||{},audio=s.audio||{},job=s.job||{};
  const available=s.available&&!data.sources.host&&state.online,busy=settingsRequest||job.status==='running';
  const operationLabels={device_scan:'Searching for Bluetooth devices…',device_pair:'Pairing / connecting…',device_disconnect:'Disconnecting device…',device_forget:'Forgetting Bluetooth pairing…',obd_select:'Selecting OBD adapter…',obd_reconnect:'Requesting reconnect…',audio_select:'Switching audio output…',audio_volume:'Setting volume…',audio_test:'Playing a two-second tone…'};
  $('device-job').textContent=!available?'Device settings unavailable. Check the vehicle service.':job.status==='running'?operationLabels[job.operation]||'Working…':job.message||'Choose a category to set up your devices.';
  if(job.id&&['complete','error','cancelled'].includes(job.status)&&lastDeviceJob!==job.id){lastDeviceJob=job.id;toast(job.message);}
  document.querySelectorAll('.bluetooth-status').forEach(el=>el.textContent=bt.available?`Bluetooth ${bt.powered?'on':'off'}${bt.discovering?' · searching':''} · ${bt.devices?.length||0} devices found` :bt.error||'Bluetooth unavailable');
  document.querySelectorAll('[data-device-scan]').forEach(button=>button.disabled=!available||!bt.available||busy);
  document.querySelectorAll('[data-device-cancel]').forEach(button=>{button.hidden=job.status!=='running'||!['device_scan','device_pair'].includes(job.operation);button.disabled=!available||settingsRequest;});
  const prompt=job.prompt;$('pairing-confirm').hidden=!prompt||job.status!=='running';
  $('pairing-code').textContent=prompt?.code||'';$('pairing-instruction').textContent=prompt?.kind==='confirm'?'Compare this code with the receiver. Pair only if they match.':'Enter this code on the receiver to finish pairing.';
  $('pairing-accept').hidden=prompt?.kind!=='confirm';$('pairing-decline').hidden=prompt?.kind!=='confirm';
  $('pairing-accept').disabled=!available||settingsRequest;$('pairing-decline').disabled=!available||settingsRequest;
  $('obd-status').textContent=available?obd.message||'No OBD adapter selected':'Vehicle service unavailable';
  const selected=(bt.devices||[]).find(d=>d.address===obd.address);
  $('obd-selected').textContent=obd.address?`${selected?.name||'Selected adapter'} · ${obd.address} · channel ${obd.channel}`:'No adapter selected';
  if(!document.activeElement?.closest('#obd-options'))$('obd-options').elements.channel.value=String(obd.channel||1);
  $('obd-reconnect').disabled=!available||!obd.address||busy;
  $('obd-disconnect').disabled=!available||!obd.address||obd.enabled===false||busy;
  $('forget-confirm').disabled=!available||busy||!forgetDevice;
  $('obd-options').querySelector('button[type="submit"]').disabled=!available||!obd.address||busy;
  renderDeviceList('obd',bt.devices||[],obd.address,busy,available&&bt.available,obd.enabled!==false);
  const audioMac=(audio.selected||audio.default||'').match(/^bluez_output\.((?:[0-9A-Fa-f]{2}_){5}[0-9A-Fa-f]{2})\./)?.[1]?.replaceAll('_',':').toUpperCase();
  renderDeviceList('audio',bt.devices||[],audioMac,busy,available&&bt.available);
  const key=JSON.stringify([audio.outputs,audio.selected]);
  if(key!==outputKey){
    outputKey=key;const select=$('audio-output').elements.output,old=select.value;
    const options=[{id:'',name:'System default',offline:false},...(audio.outputs||[])];
    if(audio.selected&&!options.some(d=>d.id===audio.selected))options.push({id:audio.selected,name:'Saved output',offline:true});
    select.replaceChildren(...options.map(d=>{const option=document.createElement('option');option.value=d.id;option.textContent=`${d.name}${d.offline?' · offline':''}`;option.disabled=d.offline;return option;}));
    select.value=document.activeElement===select&&options.some(d=>d.id===old)?old:audio.selected||'';
  }
  const chosen=(audio.outputs||[]).find(d=>d.id===(audio.selected||audio.default));
  $('audio-status').textContent=!available||!audio.available?audio.error||'Audio service unavailable':!audio.selected_available?'Saved output is offline. Connect the receiver or choose another output.':`${chosen?.name||'System default'}${audio.disabled?' · Audio disabled in LIVI':audio.muted?' · Muted':''}`;
  $('audio-output').querySelector('button[type="submit"]').disabled=!available||!audio.available||busy;
  $('audio-output').elements.output.disabled=!available||!audio.available||busy;
  $('audio-test').disabled=!available||!audio.available||!audio.selected_available||busy;
  $('audio-speakers').disabled=!available||!audio.available||busy;
  $('audio-speakers').textContent=`Display speakers: ${audio.speakers_enabled===false?'disabled':'enabled'}`;
  $('audio-speakers').setAttribute('aria-pressed',String(audio.speakers_enabled!==false));
  $('audio-speakers-status').textContent=audio.speakers_enabled===false?'Display speakers are disabled. Select Aux / headphones or Bluetooth for sound.':audio.speakers_active?'Display speakers are playing. Selecting Aux or Bluetooth silences them.':'Display speakers are silent for this output. Select display speaker output to use them.';
  $('audio-volume').disabled=!available||!audio.available||!audio.selected_available||busy;
  if(document.activeElement!==$('audio-volume')){$('audio-volume').value=Number.isFinite(audio.volume)?audio.volume:0;$('audio-volume-value').textContent=Number.isFinite(audio.volume)?`${audio.volume}%`:'--';}
  $('sensor-status').textContent=$('motion-status').textContent;
  const m=data.motion;$('sensor-detail').textContent=m.fresh?`${m.mcu_dropped} MCU queue drops · ${m.invalid_batches} invalid batches${m.clipped?' · Sensor limit reached':''}`:data.sources.motion||'Check the module and MCU sketch';
  $('sensor-calibration').textContent=$('calibration-status').textContent;
  syncPickers();
}
let pinTarget=null,pinValue='';
function showPin(){ $('pin-value').textContent=pinValue||'--';$('pin-save').disabled=!pinValue; }
[$('obd-options').elements.pin,$('audio-pin')].forEach(select=>select.addEventListener('change',()=>{
  if(select.value==='custom'){pinTarget=select;pinValue='';$('pin-pad').hidden=false;showPin();$('pin-keys').querySelector('button').focus();}
}));
['1','2','3','4','5','6','7','8','9','Clear','0','⌫'].forEach(key=>{
  const button=document.createElement('button');button.textContent=key;button.addEventListener('click',()=>{if(key==='Clear')pinValue='';else if(key==='⌫')pinValue=pinValue.slice(0,-1);else if(pinValue.length<16)pinValue+=key;showPin();});$('pin-keys').append(button);
});
$('pin-save').addEventListener('click',()=>{
  if(!pinValue||!pinTarget)return;
  if(!Array.from(pinTarget.options).some(o=>o.value===pinValue)){const option=document.createElement('option');option.value=pinValue;option.textContent=pinValue;pinTarget.add(option,pinTarget.lastElementChild);}
  pinTarget.value=pinValue;$('pin-pad').hidden=true;pinTarget.focus();pinValue='';
});
$('pin-cancel').addEventListener('click',()=>{if(pinTarget)pinTarget.selectedIndex=0;$('pin-pad').hidden=true;pinTarget?.focus();pinValue='';});
const pickerButtons=new Map();let pickerTarget=null;
function closePicker(){
  $('option-picker').hidden=true;
  pickerButtons.get(pickerTarget)?.focus();
  pickerTarget=null;
}
function syncPickers(){
  pickerButtons.forEach((button,select)=>{
    button.textContent=`${select.selectedOptions[0]?.textContent||'Choose…'} ▾`;
    button.disabled=select.disabled;
  });
}
document.querySelectorAll('select').forEach(select=>{
  select.hidden=true;
  const button=document.createElement('button');button.type='button';button.className='select-picker';button.setAttribute('aria-haspopup','dialog');
  button.setAttribute('aria-label',`${select.closest('label')?.childNodes[0]?.textContent.trim()||select.name||'Choose option'}`);
  select.after(button);pickerButtons.set(select,button);
  button.addEventListener('click',()=>{
    pickerTarget=select;$('option-title').textContent=button.getAttribute('aria-label');
    replaceChildren($('option-list'),Array.from(select.options).map(option=>{
      const choice=document.createElement('button');choice.type='button';choice.textContent=option.textContent;choice.disabled=option.disabled;choice.setAttribute('aria-current',option.selected?'true':'false');choice.dataset.value=option.value;
      choice.addEventListener('click',()=>{select.value=option.value;closePicker();select.dispatchEvent(new Event('change',{bubbles:true}));syncPickers();});return choice;
    }));
    $('option-picker').hidden=false;$('option-list').querySelector('[aria-current="true"]')?.focus();
  });
});
$('option-cancel').addEventListener('click',closePicker);
syncPickers();
initRace();initViews();initTrip();initFeedback();initVehicle();initReadings();
