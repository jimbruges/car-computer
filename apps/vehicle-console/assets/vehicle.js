'use strict';
let vehicleCardsKey='',vehicleOptionsKey='',vehicleDraft=false,vehicleMode='auto',vehicleSaving=false;
function initVehicle(){
  $('vehicle-configure').addEventListener('click',()=>{setPage('settings');setSetting('vehicle');});
  $('vehicle-layout').querySelectorAll('select').forEach(select=>select.addEventListener('change',()=>{vehicleDraft=true;vehicleMode='custom';renderVehicleSettings(state.data);}));
  document.querySelectorAll('[data-vehicle-mode]').forEach(button=>button.addEventListener('click',()=>{vehicleDraft=true;vehicleMode=button.dataset.vehicleMode;renderVehicleSettings(state.data);}));
  $('vehicle-layout-cancel').addEventListener('click',()=>{vehicleDraft=false;renderVehicleSettings(state.data);});
  $('vehicle-layout').addEventListener('submit',async event=>{
    event.preventDefault();if(vehicleSaving)return;vehicleSaving=true;
    const fields=Array.from($('vehicle-layout').querySelectorAll('select')).map(select=>select.value).filter(Boolean);
    try{await requestAction('vehicle_layout',{mode:vehicleMode,fields});vehicleDraft=false;await pollRaceState();toast('Vehicle layout saved.');}
    catch(error){toast(error.message);}
    finally{vehicleSaving=false;renderVehicleSettings(state.data);}
  });
}
function renderVehicle(data){
  const vehicle=data.vehicle||{},catalog=vehicle.catalog||[],fields=vehicle.fields||[];
  const key=JSON.stringify(fields);
  if(key!==vehicleCardsKey){
    vehicleCardsKey=key;
    const cards=fields.map(field=>{
      const item=catalog.find(i=>i.id===field)||{id:field,label:field,unit:data.signals[field]?.unit||''};
      const card=document.createElement('article'),title=document.createElement('h2'),reading=document.createElement('p'),unit=document.createElement('span'),source=document.createElement('small'),graph=document.createElement('div'),summary=document.createElement('small');
      title.textContent=item.label;reading.className='reading';reading.dataset.signal=field;reading.textContent='--';unit.textContent=item.unit;source.dataset.source=field;
      graph.className='trip-graph';graph.dataset.tripGraph=field;graph.setAttribute('aria-label','Trip summary');graph.innerHTML='<span class="trip-fill"></span><i class="trip-average" hidden></i><i class="trip-peak" hidden></i>';
      summary.className='trip-summary';summary.dataset.tripSummary=field;card.append(title,reading,unit,source,graph,summary);return card;
    });
    if(!cards.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent='Connect the car to discover its readings, or choose a custom layout in Settings.';cards.push(empty);}
    $('vehicle-cards').replaceChildren(...cards);
    $('vehicle-cards').dataset.count=fields.length;
  }
  $('vehicle-layout-status').textContent=`${vehicle.mode==='custom'?'Custom':'Automatic'} · ${fields.length} instrument${fields.length===1?'':'s'}`;
  $('vehicle-data-status').textContent=vehicle.connected?'Connected to car':fields.length?'Last car layout · waiting for live readings':'No car capabilities recorded yet';
  const recording=data.vehicle_recording||{},canRecord=Object.values(data.signals).some(s=>s.fresh);
  for(const id of ['vehicle-record','vehicle-record-saved']){const button=$(id);button.dataset.action=recording.active?'vehicle_record_stop':'vehicle_record_start';button.textContent=recording.active?'Stop vehicle log':'Record vehicle';button.disabled=!state.online||(!recording.active&&!canRecord);}
  $('vehicle-record-status').textContent=recording.active?`Recording · ${recording.count} rows · gaps marked`:'All available OBD / CAN readings · CSV';
  renderVehicleSettings(data);
}
function renderVehicleSettings(data){
  if(!data)return;
  const vehicle=data.vehicle||{},catalog=vehicle.catalog||[],form=$('vehicle-layout'),selects=Array.from(form.querySelectorAll('select'));
  const key=JSON.stringify(catalog.map(i=>[i.id,i.label,i.status]));
  if(key!==vehicleOptionsKey){
    vehicleOptionsKey=key;
    selects.forEach(select=>{const old=select.value;select.replaceChildren(...[{id:'',label:'Empty slot'},...catalog].map(item=>{const option=document.createElement('option');option.value=item.id;option.textContent=`${item.label}${item.status?' · '+item.status:''}`;return option;}));select.value=old;});
  }
  if(!vehicleDraft){vehicleMode=vehicle.mode||'auto';selects.forEach((select,i)=>select.value=vehicle.configured?.[i]||'');}
  document.querySelectorAll('[data-vehicle-mode]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.vehicleMode===vehicleMode));button.disabled=!state.online||vehicleSaving;});
  selects.forEach(select=>select.disabled=!state.online||vehicleMode==='auto'||vehicleSaving);
  form.querySelector('button[type="submit"]').disabled=!state.online||vehicleSaving;
  $('vehicle-layout-cancel').disabled=!vehicleDraft||vehicleSaving;
  $('vehicle-layout-note').textContent=vehicleDraft?'Unsaved changes · Save layout to apply':'Layout saved on this board.';
  $('vehicle-capability-status').textContent=vehicle.support_known?`ECU support checked ${new Date(vehicle.checked_at*1000).toLocaleString()}`:vehicle.last_seen?`Observed in car log ${new Date(vehicle.last_seen*1000).toLocaleString()} · ECU support mask was not saved by the older version`:'Waiting for the first car connection.';
  const rows=catalog.map(item=>{const row=document.createElement('div');row.className='capability-row';const label=document.createElement('span'),status=document.createElement('strong');label.textContent=`${item.label}${item.pid?' · '+item.pid:''}`;status.textContent=item.status;row.append(label,status);return row;});
  $('vehicle-capabilities').replaceChildren(...rows);syncPickers();
}
