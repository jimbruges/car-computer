'use strict';
const $ = id => document.getElementById(id);
const state = {token:null, data:null, page:'vehicle', theme:localStorage.getItem('vehicle-theme') || 'dark', online:false};
const descriptions = {
  P0300:'Random / multiple-cylinder misfire detected',P0301:'Cylinder 1 misfire detected',P0302:'Cylinder 2 misfire detected',
  P0303:'Cylinder 3 misfire detected',P0304:'Cylinder 4 misfire detected',P0420:'Catalyst efficiency below threshold (bank 1)',
  P0171:'System too lean (bank 1)',P0172:'System too rich (bank 1)',P0100:'Mass air flow circuit',
  P0115:'Engine coolant temperature sensor circuit',P0120:'Throttle / pedal position sensor circuit',
  P0130:'Oxygen sensor circuit (bank 1, sensor 1)',P0440:'Evaporative emission system fault'
};
function showTheme(){document.documentElement.dataset.theme=state.theme;}
showTheme();
$('theme').addEventListener('click',()=>{state.theme=state.theme==='dark'?'light':'dark';localStorage.setItem('vehicle-theme',state.theme);showTheme();drawPlot();});
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').hidden=true,6000);}
function setPage(page){state.page=page;['vehicle','motion','diagnostics','recordings'].forEach(name=>{$(name).hidden=name!==page;document.querySelector(`[data-page="${name}"]`).setAttribute('aria-current',name===page?'page':'false');});$('page-title').textContent={vehicle:'Vehicle',motion:'G forces',diagnostics:'Diagnostics',recordings:'Recordings'}[page];if(page==='motion')drawPlot();}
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
  try{await requestAction('projection');if(window.webkit?.messageHandlers?.vehicleWindow){window.webkit.messageHandlers.vehicleWindow.postMessage('close');}else{toast('LIVI projection selected. Close this browser window to return to it.');}}catch(error){toast(error.message);}
});
const axisNames={1:'+X',2:'+Y',3:'+Z','-1':'−X','-2':'−Y','-3':'−Z'};
['forward','left','up'].forEach((name,index)=>{const select=$('axes').elements[name];Object.entries(axisNames).forEach(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;select.append(option);});select.value=String(index+1);});
$('axes').addEventListener('submit',async event=>{event.preventDefault();try{await requestAction('axes',{axes:['forward','left','up'].map(name=>Number($('axes').elements[name].value))});toast('Mounting saved. Calibrate while stationary.');}catch(error){toast(error.message);}});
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
let renderedRuns='';
function renderRuns(runs){
  const key=JSON.stringify(runs);if(key===renderedRuns)return;renderedRuns=key;
  const rows=runs.map(run=>{const div=document.createElement('div');div.className='run';const p=document.createElement('p');p.textContent=`${new Date(run.started*1000).toLocaleString()} · ${run.count} samples · peak ${format(run.peak_g,2)} g`;const small=document.createElement('small');small.textContent=run.ended?`Ended: ${run.reason}`:'Recording now';p.append(small);const link=document.createElement('a');link.href=`/api/recordings/${encodeURIComponent(run.id)}.csv`;link.textContent='Export CSV';link.download='';div.append(p,link);return div;});if(!rows.length){const p=document.createElement('p');p.className='note';p.textContent='No recordings yet. Connect and calibrate the motion sensor to begin.';rows.push(p);}replaceChildren($('runs'),rows);
}
function render(data){
  state.data=data;state.online=true;
  $('connection').textContent=data.sources.host||'Vehicle service connected · Values expire when their source stops';
  document.querySelectorAll('[data-signal]').forEach(element=>{const name=element.dataset.signal,signal=data.signals[name];element.textContent=format(signal?.value,name==='batteryV'?1:0);const source=document.querySelector(`[data-source="${name}"]`);source.textContent=signal?.fresh?`${signal.source==='mcu-can'?'MCU CAN':'Bluetooth OBD'} · ${format(signal.age_ms/1000,1)} s`:'Unavailable';});
  const m=data.motion;$('forward').textContent=format(m.relative_g?.[0],2);$('left').textContent=format(m.relative_g?.[1],2);$('motion-status').textContent=m.fresh?`Modulino Movement · ${format(m.rate_hz,1)} Hz · ${m.gaps} missing samples${m.clipped?' · SENSOR LIMIT':''}`:data.sources.motion||'Motion readings expired';
  $('calibration-status').textContent=m.calibrating?'Calibrating… keep the vehicle and sensor stationary':m.calibration_error|| (m.calibration?'Stationary calibration saved for this sensor session':'Mount firmly, set axes and calibrate at rest');
  document.querySelector('[data-action="calibrate"]').disabled=!m.fresh||!!data.recording.active||m.calibrating;
  $('record').dataset.action=data.recording.active?'record_stop':'record_start';$('record').textContent=data.recording.active?'Stop recording':'Start recording';$('record').disabled=!data.recording.active&&(!m.fresh||!m.calibration||m.calibrating);
  document.querySelector('#recordings [data-action="record_stop"]').disabled=!data.recording.active;
  $('record-status').textContent=data.recording.active?`Recording · ${data.recording.count} samples · peak ${format(data.recording.peak_g,2)} g`:'No active recording';
  if(!document.activeElement?.closest('#axes'))['forward','left','up'].forEach((name,index)=>{$('axes').elements[name].value=String(m.axes[index]);});
  $('footer-sources').textContent=`OBD ${Object.values(data.signals).some(s=>s.source==='bluetooth-obd')?'OK':'--'} / MCU ${m.fresh?'OK':'--'} / LIVI ${data.livi.available?'OK':'--'}`;
  renderDiagnostics(data.diagnostics);renderRuns(data.runs);if(state.page==='motion')drawPlot();
}
function offline(){state.online=false;state.token=null;$('connection').textContent='Console disconnected. Reconnecting…';document.querySelectorAll('[data-signal]').forEach(el=>el.textContent='--');document.querySelectorAll('[data-source]').forEach(el=>el.textContent='Unavailable');$('forward').textContent='--';$('left').textContent='--';$('motion-status').textContent='Motion connection lost';$('footer-sources').textContent='OFFLINE';if(state.data)state.data.motion.fresh=false;drawPlot();document.querySelectorAll('[data-action]').forEach(button=>button.disabled=true);}
async function poll(){try{if(!state.token){const session=await fetch('/api/session',{signal:AbortSignal.timeout(2000)});if(!session.ok)throw Error();state.token=(await session.json()).token;}const response=await fetch('/api/state',{signal:AbortSignal.timeout(2000)});if(!response.ok)throw Error();render(await response.json());}catch{offline();}finally{setTimeout(poll,state.online?200:1000);}}
setInterval(()=>{$('clock').textContent=new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});},1000);
poll();
