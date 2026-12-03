'use strict';
let diagnosticTab='codes',diagnosticPage=0,recordingsTab='motion',recordingsPage=0,renderedRuns='',renderedRaceRuns='';
function setDiagnosticTab(name){diagnosticTab=name;diagnosticPage=0;renderDiagnostics(state.data?.diagnostics||{status:'idle'});}
function setRecordingsTab(name){recordingsTab=name;recordingsPage=0;renderedRuns=renderedRaceRuns='';renderSaved();}
function initViews(){
  document.querySelectorAll('[data-diagnostic-tab]').forEach(button=>button.addEventListener('click',()=>setDiagnosticTab(button.dataset.diagnosticTab)));
  document.querySelectorAll('[data-recordings-tab]').forEach(button=>button.addEventListener('click',()=>setRecordingsTab(button.dataset.recordingsTab)));
  for(const [id,step] of [['diagnostic-prev',-1],['diagnostic-next',1]])document.getElementById(id).addEventListener('click',()=>{diagnosticPage+=step;renderDiagnostics(state.data.diagnostics);});
  for(const [id,step] of [['recordings-prev',-1],['recordings-next',1]])document.getElementById(id).addEventListener('click',()=>{recordingsPage+=step;renderedRuns=renderedRaceRuns='';renderSaved();});
}
function pageControls(prefix,page,count){
  document.getElementById(`${prefix}-page`).textContent=`${page+1} / ${count}`;
  document.getElementById(`${prefix}-prev`).disabled=page===0;
  document.getElementById(`${prefix}-next`).disabled=page>=count-1;
}
function renderDiagnostics(diagnostic){
  const report=diagnostic.report,readiness=report?.readiness;
  document.getElementById('scan-status').textContent=report?`Scan ${new Date(report.scanned_at*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})} · ${diagnostic.status}`:{idle:'No diagnostic scan yet',requested:'Scan requested…',running:'Reading fault codes…',unavailable:'OBD adapter unavailable',error:'Scan failed; check ignition'}[diagnostic.status]||'Unavailable';
  document.getElementById('mil').textContent=readiness?(readiness.mil?'ON':'OFF'):'--';
  document.getElementById('code-count').textContent=readiness?String(readiness.reported_code_count):'--';
  document.getElementById('diagnostic-codes').hidden=diagnosticTab!=='codes';document.getElementById('diagnostic-readiness').hidden=diagnosticTab!=='readiness';
  document.querySelectorAll('[data-diagnostic-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.diagnosticTab===diagnosticTab?'page':'false'));
  const monitors=(readiness?.monitors||[]).filter(item=>item.supported);
  const codeCount=Math.max(0,...['stored','pending','permanent'].map(kind=>report?.codes?.[kind]?.values?.length||0));
  const count=Math.max(1,Math.ceil(diagnosticTab==='codes'?codeCount/2:monitors.length/8));
  diagnosticPage=Math.max(0,Math.min(diagnosticPage,count-1));
  for(const kind of ['stored','pending','permanent']){
    const result=report?.codes?.[kind],codes=result?.status==='ok'?result.values:null,rows=[];
    if(codes?.length){codes.slice(diagnosticPage*2,diagnosticPage*2+2).forEach(code=>{
      const li=document.createElement('li');li.textContent=code;
      const detail=document.createElement('small');detail.textContent=descriptions[code]||'Description unavailable';li.append(detail);rows.push(li);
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
  pageControls('diagnostic',diagnosticPage,count);
  document.getElementById('scan').disabled=['requested','running'].includes(diagnostic.status)||!!state.data?.sources?.host||!state.online;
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
  const runs=state.data?.runs||[],results=state.data?.race?.results||[];
  renderRuns(runs);renderRaceResults(results);
  document.getElementById('runs').hidden=recordingsTab!=='motion';document.getElementById('race-results').hidden=recordingsTab!=='race';
  document.querySelectorAll('[data-recordings-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.recordingsTab===recordingsTab?'page':'false'));
  pageControls('recordings',recordingsPage,Math.max(1,Math.ceil((recordingsTab==='motion'?runs.length:results.length)/3)));
}
