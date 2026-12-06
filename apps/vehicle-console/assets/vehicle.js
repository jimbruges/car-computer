'use strict';
let vehicleCardsKey='',vehicleOptionsKey='',vehicleCapabilitiesKey='',vehicleDraft=false,vehicleMode='auto',vehicleSaving=false,vehiclePage=0;
let instrumentTarget='vehicle';const instrumentDrafts={};
function instrumentState(data){return data?.[instrumentTarget]||{};}
function setInstrumentTarget(target){
  if(vehicleSaving||readingSaving||!['vehicle','race_instruments'].includes(target))return;
  const selects=Array.from($('vehicle-layout').querySelectorAll('select'));
  if(vehicleDraft)instrumentDrafts[instrumentTarget]={mode:vehicleMode,fields:selects.map(select=>select.value)};
  instrumentTarget=target;
  const draft=instrumentDrafts[target];vehicleDraft=!!draft;
  if(draft){vehicleMode=draft.mode;selects.forEach((select,i)=>select.value=draft.fields[i]||'');}
  renderVehicleSettings(state.data);
}
function initVehicle(){
  for(const [id,step] of [['vehicle-prev',-1],['vehicle-next',1]])$(id).addEventListener('click',()=>{
    cancelReadingHold();closeReadingPicker();vehiclePage+=step;render(state.data);
  });
  document.querySelectorAll('[data-instrument-target]').forEach(button=>button.addEventListener('click',()=>setInstrumentTarget(button.dataset.instrumentTarget)));
  $('vehicle-layout').querySelectorAll('select').forEach(select=>select.addEventListener('change',()=>{vehicleDraft=true;vehicleMode='custom';renderVehicleSettings(state.data);}));
  document.querySelectorAll('[data-vehicle-mode]').forEach(button=>button.addEventListener('click',()=>{vehicleDraft=true;vehicleMode=button.dataset.vehicleMode;renderVehicleSettings(state.data);}));
  $('vehicle-layout-cancel').addEventListener('click',()=>{delete instrumentDrafts[instrumentTarget];vehicleDraft=false;renderVehicleSettings(state.data);});
  $('vehicle-layout').addEventListener('submit',async event=>{
    event.preventDefault();if(vehicleSaving||readingSaving)return;vehicleSaving=true;
    const chosen=instrumentTarget;
    const fields=Array.from($('vehicle-layout').querySelectorAll('select')).slice(0,instrumentState(state.data).maximum||6).map(select=>select.value).filter(Boolean);
    try{await requestAction(chosen==='race_instruments'?'race_layout':'vehicle_layout',{mode:vehicleMode,fields});delete instrumentDrafts[chosen];vehicleDraft=false;await pollRaceState();toast(`${chosen==='race_instruments'?'Race Monitor':'Vehicle'} layout saved.`);}
    catch(error){toast(error.message);}
    finally{vehicleSaving=false;renderVehicleSettings(state.data);}
  });
}
function renderVehicle(data){
  const vehicle=data.vehicle||{},catalog=vehicle.catalog||[],allFields=vehicle.page_fields||vehicle.fields||[];
  // The saved layout occupies page one, even when it has fewer than six cards.
  const first=vehicle.fields||[],remaining=allFields.filter(field=>!first.includes(field));
  const pages=[first,...Array.from({length:Math.ceil(remaining.length/6)},(_,i)=>remaining.slice(i*6,i*6+6))];
  vehiclePage=Math.max(0,Math.min(vehiclePage,pages.length-1));
  const fields=pages[vehiclePage]||[];
  const key=JSON.stringify([vehiclePage,fields]);
  if(key!==vehicleCardsKey){
    vehicleCardsKey=key;
    const cards=fields.map(field=>{
      const item=catalog.find(i=>i.id===field)||{id:field,label:field,unit:data.signals[field]?.unit||''};
      const card=document.createElement('article'),title=document.createElement('h2'),reading=document.createElement('p'),unit=document.createElement('span'),source=document.createElement('small'),graph=document.createElement('div'),summary=document.createElement('small');
      title.textContent=item.label;reading.className='reading';reading.dataset.signal=field;reading.textContent='--';unit.textContent=item.unit;source.dataset.source=field;
      graph.className='trip-graph';graph.dataset.tripGraph=field;graph.setAttribute('aria-label','Trip summary');graph.innerHTML='<span class="trip-fill"></span><i class="trip-average" hidden></i><i class="trip-peak" hidden></i>';
      graph.hidden=!item.summary;
      summary.className='trip-summary';summary.dataset.tripSummary=field;card.append(title,reading,unit,source,graph,summary);
      bindReadingHold(card,'vehicle',fields.indexOf(field),vehiclePage>0?`vehicle-sensor-${field.toLowerCase()}`:null);
      return card;
    });
    if(!cards.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent='Connect the car to discover its readings, or choose a custom layout in Settings → Readings.';cards.push(empty);}
    $('vehicle-cards').replaceChildren(...cards);
    $('vehicle-cards').dataset.count=fields.length;
  }
  $('vehicle-layout-status').textContent=vehiclePage===0?`${vehicle.mode==='custom'?'Custom':'Automatic'} · ${fields.length} instruments`:'Supported readings';
  $('vehicle-page').textContent=`${vehiclePage+1} / ${pages.length}`;
  $('vehicle-prev').disabled=vehiclePage===0;$('vehicle-next').disabled=vehiclePage>=pages.length-1;
  $('vehicle-data-status').textContent=vehicle.connected?'Connected to car':fields.length?'Last car layout · waiting for live readings':'No car capabilities recorded yet';
  const recording=data.vehicle_recording||{},canRecord=Object.values(data.signals).some(s=>s.fresh);
  for(const id of ['vehicle-record','vehicle-record-saved']){const button=$(id);button.dataset.action=recording.active?'vehicle_record_stop':'vehicle_record_start';button.textContent=recording.active?'Stop vehicle log':'Record vehicle';button.disabled=!state.online||(!recording.active&&!canRecord);}
  $('vehicle-record-status').textContent=recording.active?`Recording · ${recording.count} rows · gaps marked`:'All available OBD / CAN readings · CSV';
  renderVehicleSettings(data);
}
function renderVehicleSettings(data){
  if(!data)return;
  const vehicle=instrumentState(data),catalog=vehicle.catalog||[],form=$('vehicle-layout'),selects=Array.from(form.querySelectorAll('select'));
  const race=instrumentTarget==='race_instruments',maximum=vehicle.maximum||(race?4:6);
  $('instrument-layout-title').textContent=race?'Race Monitor instruments':'Vehicle instruments';
  $('instrument-layout-help').textContent=race?'Automatic fills the main reading and up to three bars with available car data. Custom chooses their order. You can also hold an instrument for three seconds to change it.':'Automatic uses the car’s available readings. Custom chooses up to six instruments and their order. You can also hold a reading for three seconds to change it.';
  document.querySelectorAll('[data-instrument-target]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.instrumentTarget===instrumentTarget));button.disabled=!state.online||vehicleSaving;});
  const key=JSON.stringify(catalog.map(i=>[i.id,i.label,i.status]));
  if(key!==vehicleOptionsKey){
    vehicleOptionsKey=key;
    selects.forEach(select=>{const old=select.value;select.replaceChildren(...[{id:'',label:'Empty slot'},...catalog].map(item=>{const option=document.createElement('option');option.value=item.id;option.textContent=`${item.label}${item.status?' · '+item.status:''}`;return option;}));select.value=old;});
  }
  if(!vehicleDraft){vehicleMode=vehicle.mode||'auto';selects.forEach((select,i)=>select.value=vehicle.configured?.[i]||'');}
  document.querySelectorAll('[data-vehicle-mode]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.vehicleMode===vehicleMode));button.disabled=!state.online||vehicleSaving;});
  selects.forEach((select,i)=>{select.closest('label').hidden=i>=maximum;select.closest('label').firstChild.textContent=race?(i===0?'Main reading':`Bar ${i}`):`Slot ${i+1}`;select.disabled=!state.online||vehicleMode==='auto'||vehicleSaving||i>=maximum;});
  form.querySelector('button[type="submit"]').disabled=!state.online||vehicleSaving;
  $('vehicle-layout-cancel').disabled=!vehicleDraft||vehicleSaving;
  $('vehicle-layout-note').textContent=vehicleDraft?'Unsaved changes · Save layout to apply':'Layout saved on this board.';
  const offered=catalog.filter(item=>item.supported===true),seen=catalog.filter(item=>item.observed),raw=vehicle.raw_only_pids||[];
  $('vehicle-capability-status').textContent=(vehicle.support_known?`${offered.length} readings advertised by ECU · ${seen.length} observed · checked ${new Date(vehicle.checked_at*1000).toLocaleString()}`:seen.length?`${seen.length} readings observed in car log · support mask not yet recorded`:'Waiting for the first car connection.')+(raw.length?` · ${raw.length} further PIDs saved as raw evidence`:'');
  const capabilitiesKey=JSON.stringify(catalog.map(item=>[item.id,item.status]));
  if(capabilitiesKey!==vehicleCapabilitiesKey){
    vehicleCapabilitiesKey=capabilitiesKey;
    const rows=catalog.map(item=>{const row=document.createElement('div');row.className='capability-row';const label=document.createElement('span'),status=document.createElement('strong');label.textContent=`${item.label}${item.pid?' · '+item.pid:''}`;status.textContent=item.status;row.append(label,status);return row;});
    $('vehicle-capabilities').replaceChildren(...rows);
  }
  syncPickers();
}
