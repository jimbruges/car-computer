'use strict';
let raceTab='monitor',raceConfigKey='',raceViewAt=0,raceBusy=false;
let raceInstrumentsKey='';
function setRaceTab(name){
  cancelReadingHold();raceTab=name;
  document.querySelectorAll('[data-race-panel]').forEach(panel=>panel.hidden=panel.dataset.racePanel!==name);
  document.querySelectorAll('[data-race-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.raceTab===name?'page':'false'));
  if(name==='monitor'||name==='motion')drawPlot();
  renderReadings(state.data);
}
function initRace(){
  document.querySelectorAll('[data-race-tab]').forEach(button=>button.addEventListener('click',()=>setRaceTab(button.dataset.raceTab)));
  document.getElementById('open-gforces').addEventListener('click',()=>setRaceTab('motion'));
  document.getElementById('open-race-setup').addEventListener('click',()=>{setPage('settings');setSetting('race');});
  for(let rpm=3000;rpm<=8000;rpm+=500){const option=document.createElement('option');option.value=rpm;option.textContent=`${rpm} rpm`;document.getElementById('race-config').elements.shift.append(option);}
  for(let i=0;i<10;i++){const segment=document.createElement('span');document.getElementById('shift-segments').append(segment);}
  document.querySelectorAll('[data-race-action]').forEach(button=>button.addEventListener('click',async()=>{
    if(raceBusy)return;raceBusy=true;if(state.data)renderRace(state.data);
    try{await requestAction(button.dataset.raceAction,button.dataset.mode?{mode:button.dataset.mode}:{});await pollRaceState();}
    catch(error){toast(error.message);}
    finally{raceBusy=false;if(state.data)renderRace(state.data);}
  }));
  document.getElementById('race-config').addEventListener('submit',async event=>{
    event.preventDefault();if(raceBusy)return;const form=event.currentTarget;raceBusy=true;if(state.data)renderRace(state.data);
    try{await requestAction('race_config',{distance_m:Number(form.elements.distance.value),shift_rpm:Number(form.elements.shift.value)});toast('Race setup saved.');await pollRaceState();}
    catch(error){toast(error.message);}
    finally{raceBusy=false;if(state.data)renderRace(state.data);}
  });
}
async function pollRaceState(){const response=await fetch('/api/state',{signal:AbortSignal.timeout(2000)});if(response.ok)render(await response.json());}
function raceViewLease(){
  if(state.page==='race'&&state.token&&Date.now()-raceViewAt>5000){raceViewAt=Date.now();requestAction('race_view',{active:true}).catch(()=>{});}
}
function lapTime(seconds){if(!Number.isFinite(seconds))return '--';const tenths=Math.floor(Math.max(0,seconds)*10);return `${Math.floor(tenths/600)}:${String(Math.floor(tenths/10)%60).padStart(2,'0')}.${tenths%10}`;}
function renderRaceInstruments(data){
  const layout=data.race_instruments||{},fields=layout.fields||[],catalog=layout.catalog||[];
  const showGear=catalog.some(item=>item.id==='gear'&&item.available)&&!fields.includes('gear');
  const key=JSON.stringify([fields,showGear]);
  if(key!==raceInstrumentsKey){
    raceInstrumentsKey=key;
    const cards=fields.map((field,index)=>{
      const item=catalog.find(i=>i.id===field)||{label:field,unit:data.signals[field]?.unit||''};
      const card=document.createElement('article'),title=document.createElement('h2'),reading=document.createElement('p'),unit=document.createElement('span');
      title.textContent=item.label;reading.className='reading';reading.dataset.raceReading=field;unit.textContent=item.unit;
      card.dataset.raceInstrument=field;
      if(index===0){
        card.className='speed-instrument';const content=document.createElement('div'),current=document.createElement('div'),source=document.createElement('small'),summary=document.createElement('small');
        current.className='speed-current';current.append(reading,unit);source.dataset.raceSource=field;summary.className='trip-summary';summary.dataset.tripSummary=field;
        content.append(title,current,source,summary);card.append(content);
        if(showGear){const gear=document.createElement('div');gear.className='gear-instrument';gear.innerHTML='<h2>Gear</h2><p class="reading" data-race-gear>--</p>';card.append(gear);}
      }else{
        card.className='bar-instrument';const bar=document.createElement('div'),current=document.createElement('div');
        const scale=item.scale||TRIP_SCALES[field]||[0,100];
        bar.id=`race-bar-${field}`;bar.className='instrument-bar';bar.dataset.tripGraph=field;bar.dataset.raceBar=field;
        bar.setAttribute('aria-label',`${item.label} ${item.unit}`);bar.setAttribute('aria-valuemin',scale[0]);bar.setAttribute('aria-valuemax',scale[1]);
        bar.innerHTML='<span></span><i class="trip-average" hidden></i><i class="trip-peak" hidden></i>';current.append(reading,unit);card.append(title,bar,current);
        bar.hidden=!item.summary;
      }
      bindReadingHold(card,'race_instruments',index);return card;
    });
    if(!cards.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent='Connect the car to discover its instruments, or configure them in Settings → Readings.';cards.push(empty);}
    document.getElementById('race-values').replaceChildren(...cards);
  }
  document.querySelectorAll('[data-race-reading]').forEach(element=>{const field=element.dataset.raceReading,signal=data.signals[field];element.textContent=signalText(field,signal?.fresh?signal.value:null);});
  document.querySelectorAll('[data-race-source]').forEach(element=>{
    const field=element.dataset.raceSource,signal=data.signals[field],item=catalog.find(i=>i.id===field);
    element.textContent=!state.online?'Unavailable':signal?.fresh?`${signal.source==='mcu-can'?'MCU CAN':'Bluetooth OBD'} · ${format(signal.age_ms/1000,1)} s`:item?.status||'Fresh reading unavailable';
  });
  document.querySelectorAll('[data-race-bar]').forEach(bar=>{
    const field=bar.dataset.raceBar,signal=data.signals[field],value=signal?.fresh?signal.value:null,scale=catalog.find(item=>item.id===field)?.scale||TRIP_SCALES[field]||[0,100];
    const maximum=field==='rpm'?(data.race.config.shift_rpm||scale[1]):scale[1];
    const high=Math.max(maximum,data.trip?.vehicle?.[field]?.max||0,Number.isFinite(value)?value:0),low=scale[0];
    bar.dataset.available=String(Number.isFinite(value));bar.setAttribute('aria-valuemin',low);bar.setAttribute('aria-valuemax',high);
    if(Number.isFinite(value))bar.setAttribute('aria-valuenow',Math.max(low,Math.min(high,value)));else bar.removeAttribute('aria-valuenow');
    bar.firstElementChild.style.width=`${Number.isFinite(value)?Math.max(0,Math.min(100,(value-low)/(high-low)*100)):0}%`;
    bar.closest('article').title=!state.online?'Unavailable':signal?.fresh?`${signal.source==='mcu-can'?'MCU CAN':'Bluetooth OBD'} · ${catalog.find(item=>item.id===field)?.label||field}`:catalog.find(item=>item.id===field)?.status||'Unavailable';
  });
  const gear=data.signals.gear;
  document.querySelectorAll('[data-race-gear]').forEach(element=>element.textContent=gear?.fresh&&Number.isInteger(gear.value)&&gear.value>=1&&gear.value<=10?String(gear.value):'--');
}
function renderRace(data){
  const r=data.race;if(!r)return;
  raceViewLease();
  const online=state.online&&!raceBusy,l=r.launch||{},laps=r.laps||{},config=r.config;
  renderRaceInstruments(data);
  const light=document.getElementById('shift-light');light.dataset.shift=String(online&&r.shift);
  document.getElementById('shift-label').textContent=!config.shift_rpm?'Set shift RPM in Settings':!Number.isFinite(r.rpm)?`Shift at ${config.shift_rpm} rpm · waiting for RPM`:r.shift?'SHIFT ↑':`${format(r.rpm)} / ${config.shift_rpm} rpm`;
  document.querySelectorAll('#shift-segments span').forEach((segment,i)=>segment.classList.toggle('lit',online&&config.shift_rpm>0&&Number.isFinite(r.rpm)&&r.rpm>=config.shift_rpm*(.5+i*.05)));
  const m=data.motion,g=m.relative_g||m.mapped_raw_g;
  document.getElementById('race-g-values').textContent=m.fresh&&g?`F ${format(g[0],2)} / L ${format(g[1],2)} g${m.calibration?'':' · RAW'}`:'Movement unavailable';
  const key=JSON.stringify(config);
  const form=document.getElementById('race-config');
  if(key!==raceConfigKey){raceConfigKey=key;form.elements.distance.value=String(config.distance_m);form.elements.shift.value=String(config.shift_rpm);syncPickers();}
  const busy=['armed','running'].includes(l.status)||laps.active;
  form.querySelectorAll('select,button').forEach(control=>control.disabled=!online||busy);syncPickers();
  document.getElementById('distance-title').textContent=config.distance_m===402.336?'¼ mile':`${config.distance_m} m`;
  document.getElementById('launch-status').textContent=l.message;
  document.getElementById('launch-arm').disabled=!online||!l.can_arm||['armed','running'].includes(l.status);
  document.getElementById('launch-cancel').disabled=!online||!['armed','running'].includes(l.status);
  const last=[...(r.results||[])].reverse().find(item=>item.kind==='launch');
  const run=['armed','running','complete'].includes(l.status)?l:last;
  for(const [suffix,target] of [['100','0_100_kph'],['60','0_60_mph'],['distance','distance']]){
    const result=run?.times?.[target];
    document.getElementById(`time-${suffix}`).textContent=result?`~${format(result.seconds,1)}`:'--';
    document.getElementById(`quality-${suffix}`).textContent=result?`${run.status==='invalid'?'INVALID RUN · ':''}sample bracket ${format(result.sampling_window_s,1)} s`:'Awaiting target crossing';
  }
  document.getElementById('launch-elapsed').textContent=format(l.elapsed_s,1);
  document.getElementById('launch-distance').textContent=format(run?.distance_m);
  document.getElementById('launch-peak').textContent=format(run?.peak_g,2);
  document.getElementById('lap-status').textContent=laps.active?'Lap timer running · tap Mark lap at the line':'Start laps, then mark each finish-line crossing.';
  const completed=laps.completed||[],best=completed.length?Math.min(...completed.map(item=>item.seconds)):null;
  document.getElementById('lap-current').textContent=lapTime(laps.elapsed_s);
  document.getElementById('lap-last').textContent=lapTime(completed.at(-1)?.seconds);
  document.getElementById('lap-best').textContent=lapTime(best);
  document.getElementById('lap-count').textContent=`${completed.length} completed laps · manual`;
  document.getElementById('lap-distance').textContent=Number.isFinite(laps.distance_m)?`${format(laps.distance_m)} m ${laps.distance_complete?'estimated':'partial'}`:'Distance unavailable';
  document.getElementById('lap-start').disabled=!online||laps.active;
  document.getElementById('lap-mark').disabled=!online||!laps.active||laps.mode!=='manual';
  document.getElementById('lap-stop').disabled=!online||!laps.active;
  renderRaceResults(r.results||[]);
}
