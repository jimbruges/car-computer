'use strict';
let diagnosticTab='codes',diagnosticPage=0,recordingsTab='vehicle',recordingsPage=0,renderedRuns='',renderedRaceRuns='',renderedVehicleRuns='',diagnosticKey='';
let codeDetail=null,clearConfirmation=null,clearBusy=false,diagnosticNotice='';
function setDiagnosticTab(name){cancelReadingHold();diagnosticTab=name;diagnosticPage=0;diagnosticKey='';renderDiagnostics(state.data?.diagnostics||{status:'idle'});if(name==='recordings')renderSaved();renderReadings(state.data);}
function setRecordingsTab(name){recordingsTab=name;recordingsPage=0;renderedRuns=renderedRaceRuns=renderedVehicleRuns='';renderSaved();}
function initViews(){
  $('clear-engine-off').addEventListener('change',()=>renderDiagnostics(state.data?.diagnostics||{}));
  document.querySelectorAll('[data-diagnostic-tab]').forEach(button=>button.addEventListener('click',()=>setDiagnosticTab(button.dataset.diagnosticTab)));
  document.querySelectorAll('[data-recordings-tab]').forEach(button=>button.addEventListener('click',()=>setRecordingsTab(button.dataset.recordingsTab)));
  for(const [id,step] of [['diagnostic-prev',-1],['diagnostic-next',1]])document.getElementById(id).addEventListener('click',()=>{diagnosticPage+=step;renderDiagnostics(state.data.diagnostics);});
  for(const [id,step] of [['recordings-prev',-1],['recordings-next',1]])document.getElementById(id).addEventListener('click',()=>{recordingsPage+=step;renderedRuns=renderedRaceRuns='';renderSaved();});
  $('code-detail-back').addEventListener('click',()=>setDiagnosticTab('codes'));
  $('clear-cancel').addEventListener('click',()=>{clearConfirmation=null;$('clear-dialog').hidden=true;$('clear-open').focus();});
  $('clear-open').addEventListener('click',async()=>{
    if(clearBusy)return;clearBusy=true;
    try{let result=await requestAction('clear_prepare');
      const deadline=Date.now()+45000;
      if(result.status==='requested')toast('Checking fresh speed, RPM and engine-off readings…');
      while(result.status==='requested'){
        if(Date.now()>deadline)throw Error('Engine-off checks took too long. Check the adapter and retry.');
        await new Promise(resolve=>setTimeout(resolve,700));result=await requestAction('clear_prepare');
      }
      clearConfirmation=result.confirmation;
      $('clear-engine-off').checked=false;$('clear-engine-check').hidden=!result.engine_off_confirmation_required;$('clear-engine-note').hidden=!result.engine_off_confirmation_required;
      $('clear-engine-note').textContent=`The ECU reports ${result.reported_rpm} RPM with engine-off pressure/load. This can be a held value. Confirm the engine is physically off; fresh checks must remain unchanged for five seconds.`;
      $('clear-dialog').hidden=false;$('clear-cancel').focus();setTimeout(()=>{if(clearConfirmation===result.confirmation){clearConfirmation=null;$('clear-confirm').disabled=true;toast('Clear confirmation expired. Keep codes and open it again.');}},result.expires_in*1000);}
    catch(error){toast(error.message);}
    finally{clearBusy=false;renderDiagnostics(state.data?.diagnostics||{});}
  });
  $('clear-confirm').addEventListener('click',async()=>{
    if(clearBusy||!clearConfirmation)return;clearBusy=true;const confirmation=clearConfirmation;clearConfirmation=null;
    try{await requestAction('clear_codes',{confirmation,engine_off:$('clear-engine-off').checked});$('clear-dialog').hidden=true;toast('Clear requested. Checking the vehicle before sending it…');}
    catch(error){toast(error.message);$('clear-dialog').hidden=true;}
    finally{clearBusy=false;renderDiagnostics(state.data?.diagnostics||{});}
  });
}
function referencePages(text){
  const words=(text||'No additional reference description available.').split(/\s+/),pages=[];let line='';
  for(const word of words){if(line.length+word.length>380){pages.push(line);line='';}line+=(line?' ':'')+word;}
  if(line)pages.push(line);return pages;
}
async function showCodeDetail(code,title){
  codeDetail={code,title,description:'Loading offline reference…',reference:'Local code database'};setDiagnosticTab('detail');
  try{const result=await requestAction('code_description',{code});if(codeDetail?.code===code){codeDetail={code,...result};renderDiagnostics(state.data.diagnostics);}}
  catch(error){if(codeDetail?.code===code){codeDetail.description='The reference service is unavailable. The saved code and title remain above.';renderDiagnostics(state.data.diagnostics);}}
}
function faultContext(report,code){
  const lines=['ECU fault date/time: not supplied by standard OBD.'];
  const observed=Object.values(report?.observations?.[code]||{});
  if(observed.length){
    lines.push(`First seen by this console: ${new Date(Math.min(...observed.map(i=>i.first_observed_at))*1000).toLocaleString()}.`);
    lines.push(`Last seen by this console: ${new Date(Math.max(...observed.map(i=>i.last_observed_at))*1000).toLocaleString()}.`);
  }else if(report?.scanned_at)lines.push(`Seen in the saved console scan: ${new Date(report.scanned_at*1000).toLocaleString()}. Earlier occurrence time is unknown.`);
  const frame=report?.freeze_frame;
  if(frame?.status==='available'&&frame.code===code){
    lines.push('ECU freeze frame (historical conditions when this code was captured): '+Object.entries(frame.values||{}).map(([id,value])=>`${readingMetric(id)?.label||id} ${signalText(id,value)} ${readingMetric(id)?.unit||''}`).join('; ')+'.');
  }else lines.push('No matching standard freeze-frame conditions were returned.');
  for(const [id,value] of Object.entries(report?.counters||{})){
    const item=readingMetric(id),limit=item?.range?.[1];
    lines.push(`${item?.label||id}: ${signalText(id,value)} ${item?.unit||''}${value===limit?' (counter limit)':''}.`);
  }
  lines.push('These counters describe engine/emissions history, not the age of this individual fault. Times use the board clock.');
  return lines.join(' ');
}
function pageControls(prefix,page,count){
  document.getElementById(`${prefix}-page`).textContent=`${page+1} / ${count}`;
  document.getElementById(`${prefix}-prev`).disabled=page===0;
  document.getElementById(`${prefix}-next`).disabled=page>=count-1;
}
function renderDiagnostics(diagnostic){
  const report=diagnostic.report,readiness=report?.readiness;
  const connected=state.data?.vehicle?.connected;
  document.getElementById('scan-status').textContent=report?`${connected?'Last scan':'Saved scan'} ${new Date(report.scanned_at*1000).toLocaleString([],{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})} · ${diagnostic.status}`:{idle:'No diagnostic scan yet',requested:'Scan requested…',running:'Reading fault codes…',unavailable:'OBD adapter unavailable',error:'Scan failed; check ignition'}[diagnostic.status]||'Unavailable';
  document.getElementById('mil').textContent=readiness?(readiness.mil?'ON':'OFF'):'--';
  document.getElementById('code-count').textContent=readiness?String(readiness.reported_code_count):'--';
  document.getElementById('diagnostic-codes').hidden=diagnosticTab!=='codes';document.getElementById('diagnostic-readiness').hidden=diagnosticTab!=='readiness';
  $('diagnostic-detail').hidden=diagnosticTab!=='detail';
  document.querySelector('#diagnostics .diagnostic-summary').hidden=['detail','recordings'].includes(diagnosticTab);
  $('diagnostic-actions').hidden=diagnosticTab==='recordings';$('diagnostic-pager').hidden=diagnosticTab==='recordings';$('recordings').hidden=diagnosticTab!=='recordings';
  document.querySelector('#diagnostics>.tabs').hidden=diagnosticTab==='detail';
  document.querySelectorAll('[data-diagnostic-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.diagnosticTab===diagnosticTab?'page':'false'));
  const monitors=(readiness?.monitors||[]).filter(item=>item.supported);
  const codeCount=Math.max(0,...['stored','pending','permanent'].map(kind=>report?.codes?.[kind]?.values?.length||0));
  const details=referencePages(codeDetail?faultContext(report,codeDetail.code)+' '+codeDetail.description:'');
  const count=diagnosticTab==='detail'?details.length:Math.max(1,Math.ceil(diagnosticTab==='codes'?codeCount/2:monitors.length/8));
  diagnosticPage=Math.max(0,Math.min(diagnosticPage,count-1));
  const key=JSON.stringify([report,diagnosticTab,diagnosticPage]);
  if(diagnosticKey!==key){diagnosticKey=key;for(const kind of ['stored','pending','permanent']){
    const result=report?.codes?.[kind],codes=result?.status==='ok'?result.values:null,rows=[];
    if(codes?.length){codes.slice(diagnosticPage*2,diagnosticPage*2+2).forEach(code=>{
      const li=document.createElement('li'),button=document.createElement('button');button.className='code-choice';button.textContent=code;
      const title=report.descriptions?.[code]||'Manufacturer-specific or unlisted code';
      const detail=document.createElement('small');detail.textContent=title;button.append(detail);button.addEventListener('click',()=>showCodeDetail(code,title));li.append(button);rows.push(li);
    });}
    if(!rows.length){const li=document.createElement('li');li.textContent=codes?(codes.length?'No more codes':'No codes reported'):report?'Not supported':'Not scanned';rows.push(li);}
    document.getElementById(`codes-${kind}`).replaceChildren(...rows);
  }
  const rows=monitors.slice(diagnosticPage*8,diagnosticPage*8+8).map(item=>{
    const row=document.createElement('div');row.className='monitor';const name=document.createElement('span');name.textContent=item.name;
    const value=document.createElement('strong');value.textContent=item.ready?'READY':'NOT READY';row.append(name,value);return row;
  });
  if(!rows.length){const row=document.createElement('p');row.className='note';row.textContent=report?'Readiness unavailable':'Read fault codes to check readiness.';rows.push(row);}
  document.getElementById('diagnostic-readiness').replaceChildren(...rows);
  }
  if(diagnosticTab==='detail'&&codeDetail){$('code-detail-title').textContent=`${codeDetail.code} · ${codeDetail.title}`;$('code-detail-text').textContent=details[diagnosticPage];$('code-detail-source').textContent=codeDetail.reference;}
  pageControls('diagnostic',diagnosticPage,count);
  const busy=['requested','running'].includes(diagnostic.status);
  document.getElementById('scan').disabled=busy||!connected||!!state.data?.sources?.host||!state.online;
  $('clear-open').disabled=busy||clearBusy||!report||!connected||!state.online;
  $('clear-confirm').disabled=clearBusy||!clearConfirmation||!state.online||(!$('clear-engine-check').hidden&&!$('clear-engine-off').checked);
  const notice=diagnostic.error||diagnostic.clear?.message;
  if(notice&&notice!==diagnosticNotice){diagnosticNotice=notice;toast(notice);}
}
function renderRuns(runs){
  const count=Math.max(1,Math.ceil(runs.length/3));if(recordingsTab==='motion')recordingsPage=Math.max(0,Math.min(recordingsPage,count-1));
  const key=JSON.stringify([runs,recordingsPage]);if(key===renderedRuns)return;renderedRuns=key;
  const rows=runs.slice(recordingsPage*3,recordingsPage*3+3).map(run=>{
    const row=document.createElement('div');row.className='run';const text=document.createElement('p');text.textContent=`${new Date(run.started*1000).toLocaleString()} · ${run.count} samples`;
    const detail=document.createElement('small');detail.textContent=`Peak ${format(run.peak_g,2)} g · ${run.ended?run.reason:'Recording'}`;text.append(detail);
    const link=document.createElement('a');link.href=`/api/recordings/${encodeURIComponent(run.id)}.csv`;link.textContent='Export CSV';link.download='';row.append(text,link);return row;
  });
  if(!rows.length){const row=document.createElement('p');row.className='empty-state';row.textContent='No motion logs yet. Record from Race Monitor → G forces.';rows.push(row);}
  document.getElementById('runs').replaceChildren(...rows);
}
function renderRaceResults(results){
  const count=Math.max(1,Math.ceil(results.length/3));if(recordingsTab==='race')recordingsPage=Math.max(0,Math.min(recordingsPage,count-1));
  const key=JSON.stringify([results,recordingsPage]);if(key===renderedRaceRuns)return;renderedRaceRuns=key;
  const rows=[...results].reverse().slice(recordingsPage*3,recordingsPage*3+3).map(item=>{
    const row=document.createElement('div');row.className='run';const title=document.createElement('p');const detail=document.createElement('small');
    if(item.kind==='lap'){title.textContent=`Lap · ${lapTime(item.seconds)}`;detail.textContent=item.distance_complete?`${format(item.distance_m)} m estimated · manual timer`:'Manual timer · distance incomplete/unavailable';}
    else if(item.status==='complete'){title.textContent=`${item.target_m} m · ~${format(item.times?.distance?.seconds,1)} s`;detail.textContent=`${item.source} · ${item.start_method}`;}
    else{title.textContent='Invalid run';detail.textContent=item.reason;}
    title.append(detail);row.append(title);return row;
  });
  if(!rows.length){const row=document.createElement('p');row.className='empty-state';row.textContent='No completed runs or laps yet.';rows.push(row);}
  document.getElementById('race-results').replaceChildren(...rows);
}
function renderSaved(){
  const runs=state.data?.runs||[],results=state.data?.race?.results||[],vehicleRuns=state.data?.vehicle_runs||[];
  if(recordingsTab==='vehicle')recordingsPage=Math.max(0,Math.min(recordingsPage,Math.max(1,Math.ceil(vehicleRuns.length/3))-1));
  const key=JSON.stringify([vehicleRuns,recordingsPage]);
  if(key!==renderedVehicleRuns){renderedVehicleRuns=key;const rows=vehicleRuns.slice(recordingsPage*3,recordingsPage*3+3).map(run=>{
    const row=document.createElement('div');row.className='run';const text=document.createElement('p');text.textContent=`${new Date(run.started*1000).toLocaleString()} · ${run.count} rows`;
    const detail=document.createElement('small');detail.textContent=`OBD / CAN · ${run.ended?run.reason:'Recording'} · actual observations and gaps`;text.append(detail);
    const link=document.createElement('a');link.href=`/api/vehicle-recordings/${encodeURIComponent(run.id)}.csv`;link.textContent='Export CSV';link.download='';row.append(text,link);return row;
  });if(!rows.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent='Connect the car, then Record vehicle. Logs keep running when you return to LIVI.';rows.push(empty);}$('vehicle-runs').replaceChildren(...rows);}
  renderRuns(runs);renderRaceResults(results);
  $('vehicle-runs').hidden=recordingsTab!=='vehicle';$('vehicle-log-controls').hidden=recordingsTab!=='vehicle';$('motion-log-controls').hidden=recordingsTab!=='motion';
  document.getElementById('runs').hidden=recordingsTab!=='motion';document.getElementById('race-results').hidden=recordingsTab!=='race';
  document.querySelectorAll('[data-recordings-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.recordingsTab===recordingsTab?'page':'false'));
  pageControls('recordings',recordingsPage,Math.max(1,Math.ceil((recordingsTab==='vehicle'?vehicleRuns.length:recordingsTab==='motion'?runs.length:results.length)/3)));
}
