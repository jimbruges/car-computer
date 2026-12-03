'use strict';
const $ = id => document.getElementById(id);
function savedTheme(){try{return localStorage.getItem('vehicle-theme');}catch{return null;}}
const previousTheme=savedTheme();
const state = {token:null, data:null, page:'vehicle', setting:'obd', theme:consoleTheme(previousTheme)?previousTheme:DEFAULT_CONSOLE_THEME, online:false, themeOverride:false};
const descriptions = {
  P0300:'Random / multiple-cylinder misfire detected',P0301:'Cylinder 1 misfire detected',P0302:'Cylinder 2 misfire detected',
  P0303:'Cylinder 3 misfire detected',P0304:'Cylinder 4 misfire detected',P0420:'Catalyst efficiency below threshold (bank 1)',
  P0171:'System too lean (bank 1)',P0172:'System too rich (bank 1)',P0100:'Mass air flow circuit',
  P0115:'Engine coolant temperature sensor circuit',P0120:'Throttle / pedal position sensor circuit',
  P0130:'Oxygen sensor circuit (bank 1, sensor 1)',P0440:'Evaporative emission system fault'
};
function showTheme(){
  if(!consoleTheme(state.theme))state.theme=DEFAULT_CONSOLE_THEME;
  document.documentElement.dataset.theme=state.theme;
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
function setPage(page){state.page=page;['vehicle','motion','diagnostics','recordings','settings'].forEach(name=>{$(name).hidden=name!==page;document.querySelector(`[data-page="${name}"]`).setAttribute('aria-current',name===page?'page':'false');});$('page-title').textContent={vehicle:'Vehicle',motion:'G forces',diagnostics:'Diagnostics',recordings:'Recordings',settings:'Settings'}[page];if(page==='motion')drawPlot();}
document.querySelectorAll('[data-page]').forEach(button=>button.addEventListener('click',()=>setPage(button.dataset.page)));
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
['axes','settings-axes'].forEach(id=>{
  ['forward','left','up'].forEach((name,index)=>{const select=$(id).elements[name];Object.entries(axisNames).forEach(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;select.append(option);});select.value=String(index+1);});
  $(id).addEventListener('submit',async event=>{event.preventDefault();try{await requestAction('axes',{axes:['forward','left','up'].map(name=>Number($(id).elements[name].value))});toast('Mounting saved. Calibrate while stationary.');}catch(error){toast(error.message);}});
});
function format(value,digits=0){return Number.isFinite(value)?value.toFixed(digits):'--';}
function drawPlot(){
  const canvas=$('gplot'),ctx=canvas.getContext('2d');if(!ctx)return;
  const css=getComputedStyle(document.documentElement),ink=css.getPropertyValue('--ink').trim(),line=css.getPropertyValue('--line').trim();
  ctx.clearRect(0,0,canvas.width,canvas.height);const cx=250,cy=210,scale=165;
  ctx.strokeStyle=line;ctx.lineWidth=1;[.5,1].forEach(g=>{ctx.beginPath();ctx.arc(cx,cy,g*scale,0,Math.PI*2);ctx.stroke();});ctx.beginPath();ctx.moveTo(cx-scale,cy);ctx.lineTo(cx+scale,cy);ctx.moveTo(cx,cy-scale);ctx.lineTo(cx,cy+scale);ctx.stroke();
  ctx.fillStyle=ink;ctx.font='12px monospace';ctx.textAlign='center';ctx.fillText('FORWARD',cx,24);ctx.fillText('BRAKING',cx,409);ctx.fillText('LEFT',28,cy);ctx.fillText('RIGHT',472,cy);
  const motion=state.data?.motion;if(!motion?.fresh)return;
  const trace=motion.trace||[];ctx.strokeStyle=ink;ctx.globalAlpha=.45;ctx.lineWidth=2;ctx.beginPath();trace.forEach((p,i)=>{const x=cx-Math.max(-1.1,Math.min(1.1,p.left))*scale,y=cy-Math.max(-1.1,Math.min(1.1,p.forward))*scale;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();ctx.globalAlpha=1;
  if(motion.relative_g){ctx.beginPath();ctx.arc(cx-Math.max(-1.1,Math.min(1.1,motion.relative_g[1]))*scale,cy-Math.max(-1.1,Math.min(1.1,motion.relative_g[0]))*scale,7,0,Math.PI*2);ctx.fill();}
}
function replaceChildren(element,children){element.replaceChildren(...children);}
function renderDiagnostics(diagnostic){
  const report=diagnostic.report;$('scan-status').textContent=report?`Last scan: ${new Date(report.scanned_at*1000).toLocaleString()} · ${diagnostic.status}`:{idle:'No diagnostic scan yet',requested:'Scan requested…',running:'Reading fault codes…',unavailable:'OBD adapter unavailable',error:'Scan failed; check adapter and ignition'}[diagnostic.status]||'Unavailable';
  const readiness=report?.readiness;$('mil').textContent=readiness?(readiness.mil?'ON':'OFF'):'--';$('code-count').textContent=readiness?String(readiness.reported_code_count):'--';
  ['stored','pending','permanent'].forEach(kind=>{const result=report?.codes?.[kind];const codes=result?.status==='ok'?result.values:null;const rows=[];if(codes?.length){codes.forEach(code=>{const li=document.createElement('li');li.textContent=code;const small=document.createElement('small');small.textContent=descriptions[code]||'Description unavailable; consult vehicle documentation';li.append(small);rows.push(li);});}else{const li=document.createElement('li');li.textContent=codes?'No codes reported':report?'Not supported / no valid reply':'Not scanned';rows.push(li);}replaceChildren($(`codes-${kind}`),rows);});
  const monitors=(readiness?.monitors||[]).filter(m=>m.supported).map(m=>{const div=document.createElement('div');div.className='monitor';const name=document.createElement('span');name.textContent=m.name;const status=document.createElement('span');status.textContent=m.ready?'READY':'NOT READY';div.append(name,status);return div;});if(!monitors.length){const p=document.createElement('p');p.className='note';p.textContent=report?'Readiness unavailable':'Not scanned';monitors.push(p);}replaceChildren($('readiness'),monitors);
  $('scan').disabled=['requested','running'].includes(diagnostic.status)||!!state.data?.sources?.host;
}
let renderedRuns='',savedAxesKey='';
function renderRuns(runs){
  const key=JSON.stringify(runs);if(key===renderedRuns)return;renderedRuns=key;
  const rows=runs.map(run=>{const div=document.createElement('div');div.className='run';const p=document.createElement('p');p.textContent=`${new Date(run.started*1000).toLocaleString()} · ${run.count} samples · peak ${format(run.peak_g,2)} g`;const small=document.createElement('small');small.textContent=run.ended?`Ended: ${run.reason}`:'Recording now';p.append(small);const link=document.createElement('a');link.href=`/api/recordings/${encodeURIComponent(run.id)}.csv`;link.textContent='Export CSV';link.download='';div.append(p,link);return div;});if(!rows.length){const p=document.createElement('p');p.className='note';p.textContent='No recordings yet. Connect and calibrate the motion sensor to begin.';rows.push(p);}replaceChildren($('runs'),rows);
}
function render(data){
  state.data=data;state.online=true;
  if(!state.themeOverride&&!themeSaving){
    if(data.appearance?.saved&&consoleTheme(data.appearance.theme)){
      if(state.theme!==data.appearance.theme){state.theme=data.appearance.theme;showTheme();}
    }
    else if(!themeInitialized&&consoleTheme(previousTheme)){selectTheme(previousTheme);}
  }
  themeInitialized=true;
  $('connection').textContent=data.sources.host||'Vehicle service connected · Values expire when their source stops';
  document.querySelectorAll('[data-signal]').forEach(element=>{const name=element.dataset.signal,signal=data.signals[name];element.textContent=format(signal?.value,name==='batteryV'?1:0);const source=document.querySelector(`[data-source="${name}"]`);source.textContent=signal?.fresh?`${signal.source==='mcu-can'?'MCU CAN':'Bluetooth OBD'} · ${format(signal.age_ms/1000,1)} s`:'Unavailable';});
  const m=data.motion;$('forward').textContent=format(m.relative_g?.[0],2);$('left').textContent=format(m.relative_g?.[1],2);$('motion-status').textContent=m.fresh?`Modulino Movement · ${format(m.rate_hz,1)} Hz · ${m.gaps} missing samples${m.clipped?' · SENSOR LIMIT':''}`:data.sources.motion||'Motion readings expired';
  $('calibration-status').textContent=m.calibrating?'Calibrating… keep the vehicle and sensor stationary':m.calibration_error|| (m.calibration?'Stationary calibration saved for this sensor session':'Mount firmly, set axes and calibrate at rest');
  document.querySelectorAll('[data-action="calibrate"]').forEach(button=>button.disabled=!m.fresh||!!data.recording.active||m.calibrating);
  $('record').dataset.action=data.recording.active?'record_stop':'record_start';$('record').textContent=data.recording.active?'Stop recording':'Start recording';$('record').disabled=!data.recording.active&&(!m.fresh||!m.calibration||m.calibrating);
  document.querySelector('#recordings [data-action="record_stop"]').disabled=!data.recording.active;
  $('record-status').textContent=data.recording.active?`Recording · ${data.recording.count} samples · peak ${format(data.recording.peak_g,2)} g`:'No active recording';
  const axesKey=JSON.stringify(m.axes);
  ['axes','settings-axes'].forEach(id=>{if(savedAxesKey!==axesKey)['forward','left','up'].forEach((name,index)=>{$(id).elements[name].value=String(m.axes[index]);});$(id).querySelector('button[type="submit"]').disabled=!state.online||!!data.recording.active;$(id).querySelectorAll('select').forEach(select=>select.disabled=!state.online||!!data.recording.active);});
  savedAxesKey=axesKey;
  $('footer-sources').textContent=`OBD ${Object.values(data.signals).some(s=>s.source==='bluetooth-obd')?'OK':'--'} / MCU ${m.fresh?'OK':'--'} / LIVI ${data.livi.available?'OK':'--'}`;
  renderDiagnostics(data.diagnostics);renderRuns(data.runs);renderSettings(data);syncPickers();if(state.page==='motion')drawPlot();
}
function offline(){state.online=false;state.token=null;$('connection').textContent='Console disconnected. Reconnecting…';document.querySelectorAll('[data-signal]').forEach(el=>el.textContent='--');document.querySelectorAll('[data-source]').forEach(el=>el.textContent='Unavailable');$('forward').textContent='--';$('left').textContent='--';$('motion-status').textContent='Motion connection lost';$('footer-sources').textContent='OFFLINE';if(state.data)state.data.motion.fresh=false;drawPlot();document.querySelectorAll('[data-action]').forEach(button=>button.disabled=true);if(state.data)renderSettings(state.data);}
async function poll(){try{if(!state.token){const session=await fetch('/api/session',{signal:AbortSignal.timeout(2000)});if(!session.ok)throw Error();state.token=(await session.json()).token;}const response=await fetch('/api/state',{signal:AbortSignal.timeout(2000)});if(!response.ok)throw Error();render(await response.json());}catch{offline();}finally{setTimeout(poll,state.online?200:1000);}}
function updateClock(){$('clock').textContent=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',...(state.theme.startsWith('renault-')?{hour12:false}:{})});}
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
$('obd-disable').addEventListener('click',()=>deviceAction('obd_select',{address:'',channel:1}));
for(let i=1;i<=30;i++){const option=document.createElement('option');option.value=i;option.textContent=i;$('obd-options').elements.channel.append(option);}
$('obd-options').addEventListener('submit',event=>{event.preventDefault();deviceAction('obd_select',{address:state.data?.settings?.obd?.address,channel:Number($('obd-options').elements.channel.value)});});
$('audio-output').addEventListener('submit',event=>{event.preventDefault();deviceAction('audio_select',{id:$('audio-output').elements.output.value});});
$('audio-test').addEventListener('click',()=>deviceAction('audio_test',{id:state.data?.settings?.audio?.selected||''}));
$('audio-volume').addEventListener('input',()=>{$('audio-volume-value').textContent=`${$('audio-volume').value}%`;});
$('audio-volume').addEventListener('change',()=>deviceAction('audio_volume',{id:state.data?.settings?.audio?.selected||'',volume:Number($('audio-volume').value)}));
function renderDeviceList(kind,devices,selected,busy,available){
  const filtered=devices.filter(d=>!d.phone&&(d.named||d.paired||d.serial||d.audio)&&(!d.low_energy||d.named)&&(kind==='obd'?(!d.audio||d.serial):d.audio||!d.serial));
  const key=JSON.stringify([filtered,selected,busy,available]);if(deviceKeys[kind]===key)return;deviceKeys[kind]=key;
  const rows=filtered.map(device=>{
    const row=document.createElement('div');row.className='device-row';
    const label=document.createElement('p');label.textContent=device.name;
    const info=document.createElement('small');info.textContent=`${device.address} · ${device.connected?'Connected':device.paired?'Paired':'Not paired'}${device.address===selected?' · Selected':''}${device.serial?' · Serial':''}${device.audio?' · A2DP':''}${device.low_energy?' · BLE driver required':''}`;label.append(info);
    const button=document.createElement('button');button.textContent=device.low_energy?'Unsupported':device.paired?(kind==='obd'?'Use for OBD':device.connected?'Reconnect':'Connect'):'Pair';button.disabled=busy||!available||device.low_energy||(kind==='obd'&&device.address===selected);
    button.addEventListener('click',()=>{
      if(kind==='obd'&&device.paired){deviceAction('obd_select',{address:device.address,channel:1});}
      else{deviceAction('device_pair',{address:device.address,pin:kind==='obd'?$('obd-options').elements.pin.value:$('audio-pin').value,purpose:kind});}
    });row.append(label,button);return row;
  });
  if(!rows.length){const p=document.createElement('p');p.className='note';p.textContent=available?'No suitable devices found yet. Check power/pairing mode and search.':'Bluetooth unavailable. Check the vehicle service.';rows.push(p);}
  replaceChildren($(`${kind}-devices`),rows);
}
function renderSettings(data){
  const s=data.settings||{},bt=s.bluetooth||{},obd=s.obd||{},audio=s.audio||{},job=s.job||{};
  const available=s.available&&!data.sources.host&&state.online,busy=settingsRequest||job.status==='running';
  const operationLabels={device_scan:'Searching for Bluetooth devices…',device_pair:'Pairing / connecting…',obd_select:'Selecting OBD adapter…',obd_reconnect:'Requesting reconnect…',audio_select:'Switching audio output…',audio_volume:'Setting volume…',audio_test:'Playing a two-second tone…'};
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
  ['obd-reconnect','obd-disable'].forEach(id=>$(id).disabled=!available||!obd.address||busy);
  $('obd-options').querySelector('button[type="submit"]').disabled=!available||!obd.address||busy;
  renderDeviceList('obd',bt.devices||[],obd.address,busy,available&&bt.available);
  renderDeviceList('audio',bt.devices||[],null,busy,available&&bt.available);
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
