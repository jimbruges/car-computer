'use strict';
let vehicleCardsKey='',vehicleOptionsKey='',vehicleDraft=false,vehicleMode='auto',vehicleSaving=false;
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
  $('reading-close').addEventListener('click',closeReadingPicker);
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
  const vehicle=data.vehicle||{},catalog=vehicle.catalog||[],fields=vehicle.fields||[];
  const key=JSON.stringify(fields);
  if(key!==vehicleCardsKey){
    vehicleCardsKey=key;
    const cards=fields.map(field=>{
      const item=catalog.find(i=>i.id===field)||{id:field,label:field,unit:data.signals[field]?.unit||''};
      const card=document.createElement('article'),title=document.createElement('h2'),reading=document.createElement('p'),unit=document.createElement('span'),source=document.createElement('small'),graph=document.createElement('div'),summary=document.createElement('small');
      title.textContent=item.label;reading.className='reading';reading.dataset.signal=field;reading.textContent='--';unit.textContent=item.unit;source.dataset.source=field;
      graph.className='trip-graph';graph.dataset.tripGraph=field;graph.setAttribute('aria-label','Trip summary');graph.innerHTML='<span class="trip-fill"></span><i class="trip-average" hidden></i><i class="trip-peak" hidden></i>';
      summary.className='trip-summary';summary.dataset.tripSummary=field;card.append(title,reading,unit,source,graph,summary);bindReadingHold(card,'vehicle',fields.indexOf(field));return card;
    });
    if(!cards.length){const empty=document.createElement('p');empty.className='empty-state';empty.textContent='Connect the car to discover its readings, or choose a custom layout in Settings → Readings.';cards.push(empty);}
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
  $('vehicle-capability-status').textContent=vehicle.support_known?`ECU support checked ${new Date(vehicle.checked_at*1000).toLocaleString()}`:vehicle.last_seen?`Observed in car log ${new Date(vehicle.last_seen*1000).toLocaleString()} · ECU support mask was not saved by the older version`:'Waiting for the first car connection.';
  const rows=catalog.map(item=>{const row=document.createElement('div');row.className='capability-row';const label=document.createElement('span'),status=document.createElement('strong');label.textContent=`${item.label}${item.pid?' · '+item.pid:''}`;status.textContent=item.status;row.append(label,status);return row;});
  $('vehicle-capabilities').replaceChildren(...rows);syncPickers();
}
let readingChoice=null,readingSaving=false;
function bindReadingHold(card,target,index){
  card.classList.add('editable-reading');card.tabIndex=0;
  card.setAttribute('aria-label',`${card.querySelector('h2').textContent}. Hold for three seconds or press Enter to change reading.`);
  let timer=null,press=null;
  function cancel(){if(timer!==null)clearTimeout(timer);timer=null;press=null;card.classList.remove('reading-held');}
  card.addEventListener('pointerdown',event=>{
    cancel();if(!event.isPrimary||event.button!==0||readingSaving||vehicleSaving||!state.online)return;
    press={id:event.pointerId,x:event.clientX,y:event.clientY};
    try{card.setPointerCapture(event.pointerId);}catch{}
    card.classList.add('reading-held');
    timer=setTimeout(()=>{cancel();if(card.isConnected&&card.getClientRects().length&&state.online)openReadingPicker(target,index,card);},3000);
  });
  card.addEventListener('pointermove',event=>{if(press&&(event.pointerId!==press.id||Math.hypot(event.clientX-press.x,event.clientY-press.y)>16))cancel();});
  ['pointerup','pointercancel','lostpointercapture'].forEach(name=>card.addEventListener(name,cancel));
  card.addEventListener('contextmenu',event=>event.preventDefault());
  card.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.repeat){event.preventDefault();openReadingPicker(target,index,card);}});
}
function closeReadingPicker(){
  if(readingSaving)return;
  $('reading-dialog').hidden=true;readingChoice?.card?.focus();readingChoice=null;
}
function openReadingPicker(target,index,card){
  if(readingSaving||vehicleSaving||!state.online)return;
  const layout=state.data?.[target],fields=layout?.fields?.slice();
  if(!fields||!fields[index])return;
  readingChoice={target,index,fields,card};
  const current=layout.catalog.find(item=>item.id===fields[index]);
  $('reading-title').textContent=`Change ${current?.label||'reading'}`;
  $('reading-help').textContent=`${target==='vehicle'?'Vehicle':'Race Monitor'} · selecting saves a custom layout. An existing reading swaps places.`;
  $('reading-status').textContent='';
  const rows=layout.catalog.map(item=>{
    const button=document.createElement('button');button.type='button';button.textContent=item.label;
    const detail=document.createElement('small');detail.textContent=`${item.unit}${item.unit?' · ':''}${item.status}`;button.append(detail);
    button.setAttribute('aria-pressed',String(item.id===fields[index]));button.dataset.readingOption=item.id;
    button.addEventListener('click',()=>replaceReading(item.id));return button;
  });
  if(fields.length>1){const remove=document.createElement('button');remove.type='button';remove.textContent='Remove reading';remove.addEventListener('click',()=>replaceReading(null));rows.push(remove);}
  $('reading-options').replaceChildren(...rows);$('reading-dialog').hidden=false;$('reading-close').focus();
}
async function replaceReading(field){
  const choice=readingChoice;if(!choice||readingSaving||vehicleSaving)return;
  if(field===choice.fields[choice.index]){closeReadingPicker();return;}
  if(JSON.stringify(state.data?.[choice.target]?.fields)!==JSON.stringify(choice.fields)){$('reading-status').textContent='Layout changed. Cancel and hold the reading again.';return;}
  const fields=choice.fields.slice(),duplicate=fields.indexOf(field);
  if(field===null)fields.splice(choice.index,1);
  else if(duplicate>=0){[fields[duplicate],fields[choice.index]]=[fields[choice.index],fields[duplicate]];}
  else fields[choice.index]=field;
  readingSaving=true;$('reading-close').disabled=true;$('reading-options').querySelectorAll('button').forEach(button=>button.disabled=true);
  $('reading-status').textContent='Saving…';
  try{
    await requestAction(choice.target==='vehicle'?'vehicle_layout':'race_layout',{mode:'custom',fields});
    delete instrumentDrafts[choice.target];if(instrumentTarget===choice.target)vehicleDraft=false;
    await pollRaceState();$('reading-dialog').hidden=true;readingChoice=null;
    const cards=choice.target==='vehicle'?$('vehicle-cards').querySelectorAll('.editable-reading'):$('race-values').querySelectorAll('.editable-reading');
    cards[Math.min(choice.index,cards.length-1)]?.focus();toast('Reading saved.');
  }
  catch(error){$('reading-status').textContent=error.message;}
  finally{readingSaving=false;$('reading-close').disabled=false;$('reading-options').querySelectorAll('button').forEach(button=>button.disabled=false);}
}
