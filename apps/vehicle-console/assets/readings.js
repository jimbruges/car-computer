'use strict';
// One discovery, input and rendering path for all current/future .reading
// panels. Give a new readout a stable ID and data-reading-metric catalog key.
const readoutSlots=new Map();
let readingChoice=null,readingSaving=false,readingPress=null,readoutSettingsDraft=false;
const HOLD_MS=3000;
function readingCatalog(){return state.data?.readings?.catalog||[];}
function readingMetric(id){return readingCatalog().find(item=>item.id===id);}
function signalText(id,value){
  const item=readingMetric(id);
  if(!Number.isFinite(value))return '--';
  if(item?.enum)return item.enum[String(value)]||String(value);
  if(item?.format==='hex')return '0x'+Math.round(value).toString(16).toUpperCase().padStart(2,'0');
  if(item?.format==='dtc'){
    if(value===0)return 'NONE';
    const bytes=Math.round(value);return 'PCBU'[bytes>>14]+((bytes>>12)&3)+(bytes&4095).toString(16).toUpperCase().padStart(3,'0');
  }
  return format(value,item?.digits||0);
}
function bindReadingHold(card,target,index,slot=null){
  card.dataset.readingSlot=slot||`${target.replaceAll('_','-')}-${index}`;
  card.dataset.readingTarget=target;card.dataset.readingIndex=String(index);
  const value=card.querySelector('.reading');
  if(value)value.dataset.readingMetric=value.dataset.signal||value.dataset.raceReading||value.dataset.readingMetric;
  prepareReadout(card,value);
}
function prepareReadout(card,value){
  if(!card||!value)return;
  const slot=card.dataset.readingSlot||value.id;
  if(!slot)return;
  const old=readoutSlots.get(slot);
  if(old?.card===card&&old.value===value){old.page=card.closest('section.screen')?.id||old.page;return;}
  const title=card.querySelector('h2');
  const unit=[...card.querySelectorAll('span')].find(el=>!el.closest('.trip-graph,.instrument-bar,.gear-instrument'));
  card.dataset.readingSlot=slot;card.classList.add('editable-reading');card.tabIndex=0;
  card.setAttribute('aria-haspopup','dialog');
  card.setAttribute('aria-label',`${title?.textContent||'Reading'}. Hold for three seconds or press Enter to change reading.`);
  readoutSlots.set(slot,{slot,card,value,title,unit,defaultMetric:value.dataset.readingMetric,
    defaultTitle:title?.textContent||'Reading',defaultUnit:unit?.textContent||'',
    page:card.closest('section.screen')?.id||'race',
    extras:[...card.querySelectorAll('small,.trip-graph,.instrument-bar,.g-trip-summary')].filter(el=>!el.closest('.gear-instrument')).map(el=>[el,el.hidden])});
}
function discoverReadouts(){
  for(const value of document.querySelectorAll('section.screen .reading')){
    const card=value.closest('.gear-instrument')||value.closest('article');
    if(!card)continue;
    if(!card.dataset.readingSlot&&!value.id){
      const screen=card.closest('section.screen');
      const index=[...screen.querySelectorAll('.reading')].indexOf(value);
      card.dataset.readingSlot=`${screen.id}-readout-${index}`;
    }
    // The small optional gear readout is a separate slot from its main card.
    if(card.classList.contains('gear-instrument')){
      card.dataset.readingSlot='race-gear';value.dataset.readingMetric='gear';
    }
    prepareReadout(card,value);
  }
  for(const [slot,entry] of readoutSlots)if(!entry.card.isConnected)readoutSlots.delete(slot);
}
function cancelReadingHold(){
  if(!readingPress)return;
  clearTimeout(readingPress.timer);readingPress.card.classList.remove('reading-held');readingPress=null;
}
function readoutAt(target){
  const card=target instanceof Element?target.closest('[data-reading-slot]'):null;
  if(!card||target.closest('button,a,input,select'))return null;
  return readoutSlots.get(card.dataset.readingSlot);
}
function startReadingHold(entry,kind,id,x,y){
  cancelReadingHold();
  if(!entry||readingSaving||vehicleSaving||!state.online||!$('reading-dialog').hidden)return;
  const card=entry.card;card.classList.add('reading-held');
  const timer=setTimeout(()=>{
    if(readingPress?.card!==card)return;
    cancelReadingHold();
    if(card.isConnected&&card.getClientRects().length&&state.online)openSlotPicker(entry);
  },HOLD_MS);
  readingPress={card,kind,id,x,y,timer};
}
function moveReadingHold(kind,id,x,y){
  if(readingPress?.kind!==kind)return;
  if(readingPress.id!==id||Math.hypot(x-readingPress.x,y-readingPress.y)>24)cancelReadingHold();
}
function initReadings(){
  $('reading-close').addEventListener('click',closeReadingPicker);
  $('reading-available').addEventListener('click',()=>filterReadingOptions(true));
  $('reading-all').addEventListener('click',()=>filterReadingOptions(false));
  // WebKitGTK on the UNO Q delivers real touchstart/end without pointerdown
  // during a stationary hold. Cancel native panning/context-menu recognition.
  document.addEventListener('touchstart',event=>{
    const entry=readoutAt(event.target);
    if(event.touches.length!==1){cancelReadingHold();return;}
    if(!entry)return;
    event.preventDefault();const t=event.changedTouches[0];
    startReadingHold(entry,'touch',t.identifier,t.clientX,t.clientY);
  },{passive:false});
  document.addEventListener('touchmove',event=>{
    if(readingPress?.kind!=='touch')return;
    event.preventDefault();const t=[...event.touches].find(t=>t.identifier===readingPress.id);
    if(!t||event.touches.length!==1)cancelReadingHold();else moveReadingHold('touch',t.identifier,t.clientX,t.clientY);
  },{passive:false});
  for(const type of ['touchend','touchcancel'])document.addEventListener(type,event=>{
    if(readingPress?.kind==='touch'&&[...event.changedTouches].some(t=>t.identifier===readingPress.id))cancelReadingHold();
  });
  document.addEventListener('pointerdown',event=>{
    if(readingPress?.kind==='touch'||event.isPrimary===false||event.button!==0)return;
    const entry=readoutAt(event.target);if(!entry)return;
    startReadingHold(entry,'pointer',event.pointerId,event.clientX,event.clientY);
  });
  document.addEventListener('pointermove',event=>moveReadingHold('pointer',event.pointerId,event.clientX,event.clientY));
  for(const type of ['pointerup','pointercancel','lostpointercapture'])document.addEventListener(type,()=>{
    if(readingPress?.kind==='pointer')cancelReadingHold();
  },true);
  document.addEventListener('contextmenu',event=>{if(readoutAt(event.target))event.preventDefault();});
  document.addEventListener('keydown',event=>{
    const entry=readoutAt(event.target);
    if(event.key==='Enter'&&!event.repeat&&entry){event.preventDefault();cancelReadingHold();openSlotPicker(entry);}
    if(event.key==='Escape')cancelReadingHold();
  });
  window.addEventListener('blur',cancelReadingHold);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelReadingHold();});
  const form=$('readout-layout');
  form.elements.slot.addEventListener('change',()=>{readoutSettingsDraft=false;renderReadoutSettings();});
  form.elements.metric.addEventListener('change',()=>{readoutSettingsDraft=true;});
  form.addEventListener('submit',async event=>{
    event.preventDefault();if(readingSaving)return;
    await saveReadoutOverride(form.elements.slot.value,form.elements.metric.value||null);
  });
  $('readout-reset').addEventListener('click',()=>saveReadoutOverride(form.elements.slot.value,null));
}
function closeReadingPicker(){
  if(readingSaving)return;
  $('reading-dialog').hidden=true;readingChoice?.card?.focus();readingChoice=null;
}
// Compatibility with the existing native checks and old per-page API callers.
function openReadingPicker(target,index,card){
  discoverReadouts();const entry=readoutSlots.get(card.dataset.readingSlot);if(entry)openSlotPicker(entry);
}
function openSlotPicker(entry){
  if(readingSaving||vehicleSaving||!state.online)return;
  const {card,slot}=entry,target=card.dataset.readingTarget,index=Number(card.dataset.readingIndex);
  const fields=target?state.data?.[target]?.fields?.slice():null;
  const override=state.data?.readings?.overrides?.[slot];
  const current=override||entry.defaultMetric;
  readingChoice={target,index,fields,card,slot,current,defaultMetric:entry.defaultMetric};
  $('reading-title').textContent=`Change ${entry.title?.textContent||'reading'}`;
  $('reading-help').textContent='Choose a reading for this panel. Changes save on this board and only affect the display.';
  $('reading-status').textContent='';
  const rows=readingCatalog().map(item=>{
    const button=document.createElement('button');button.type='button';button.textContent=item.label;
    const detail=document.createElement('small'),capability=state.data?.vehicle?.catalog?.find(i=>i.id===item.id);
    detail.textContent=[item.group,item.unit,capability?.status].filter(Boolean).join(' · ');button.append(detail);
    button.setAttribute('aria-pressed',String(item.id===current));button.dataset.readingOption=item.id;
    button.dataset.readingAvailable=String(item.kind!=='signal'||capability?.available===true||item.id===current||item.id===entry.defaultMetric);
    button.addEventListener('click',()=>replaceReading(item.id));return button;
  });
  const reset=document.createElement('button');reset.type='button';reset.textContent=`Original: ${entry.defaultTitle}`;reset.dataset.readingDefault='';
  const originalDetail=document.createElement('small');originalDetail.textContent=[entry.defaultUnit,'Restore this panel’s original reading'].filter(Boolean).join(' · ');reset.append(originalDetail);
  reset.addEventListener('click',()=>replaceReading('__default'));rows.unshift(reset);
  $('reading-options').replaceChildren(...rows);$('reading-dialog').hidden=false;$('reading-close').focus();
  filterReadingOptions(false);
}
function filterReadingOptions(available){
  $('reading-available').setAttribute('aria-pressed',String(available));$('reading-all').setAttribute('aria-pressed',String(!available));
  for(const button of $('reading-options').querySelectorAll('[data-reading-option]'))button.hidden=available&&button.dataset.readingAvailable!=='true';
  $('reading-options').scrollTop=0;
}
async function saveReadoutOverride(slot,metric){
  if(!slot||readingSaving||!state.online)return;
  readingSaving=true;renderReadoutSettings();
  try{await requestAction('reading_slot',{slot,metric});readoutSettingsDraft=false;await pollRaceState();$('readout-layout-status').textContent='Reading saved.';}
  catch(error){$('readout-layout-status').textContent=error.message;toast(error.message);}
  finally{readingSaving=false;renderReadoutSettings();}
}
async function replaceReading(field){
  const choice=readingChoice;if(!choice||readingSaving||vehicleSaving)return;
  if(field===choice.current){closeReadingPicker();return;}
  if(choice.fields&&JSON.stringify(state.data?.[choice.target]?.fields)!==JSON.stringify(choice.fields)){
    $('reading-status').textContent='Layout changed. Cancel and hold the reading again.';return;
  }
  readingSaving=true;$('reading-close').disabled=true;$('reading-options').querySelectorAll('button').forEach(button=>button.disabled=true);
  $('reading-status').textContent='Saving…';
  try{
    await requestAction('reading_slot',{slot:choice.slot,metric:field==='__default'?null:field});
    readoutSettingsDraft=false;await pollRaceState();$('reading-dialog').hidden=true;readingChoice=null;
    readoutSlots.get(choice.slot)?.card.focus();toast('Reading saved.');
  }catch(error){$('reading-status').textContent=error.message;}
  finally{readingSaving=false;$('reading-close').disabled=false;$('reading-options').querySelectorAll('button').forEach(button=>button.disabled=false);renderReadoutSettings();}
}
function readoutValue(item,data){
  if(!item||!state.online)return {value:null,unit:item?.unit||''};
  const motion=data.motion,race=data.race,launch=race?.launch||{},laps=race?.laps||{};
  const last=[...(race?.results||[])].reverse().find(r=>r.kind==='launch');
  const run=['armed','running','complete'].includes(launch.status)?launch:last;
  let value=null,unit=item.unit;
  if(item.kind==='signal')value=data.signals?.[item.id]?.fresh?data.signals[item.id].value:null;
  else if(item.kind==='motion'){
    const g=motion?.relative_g||motion?.mapped_raw_g;
    if(motion?.fresh&&g){value=item.axis===null?(motion.calibration?Math.hypot(g[0],g[1]):null):g[item.axis];if(!motion.calibration)unit='g · raw';}
  }else if(item.kind==='gyro')value=motion?.fresh?motion.gyro_dps?.[item.axis]:null;
  else if(item.kind==='launch-target'){value=run?.times?.[item.target]?.seconds;if(run?.status==='invalid')unit='s · invalid run';}
  else if(item.kind==='launch-elapsed')value=launch.elapsed_s;
  else if(item.kind==='launch-distance')value=run?.distance_m;
  else if(item.kind==='launch-peak')value=run?.peak_g;
  else if(item.kind==='launch-stat')value=run?.[item.target];
  else if(item.kind==='trip'){
    const stats=data.trip?.vehicle?.speedKph;value=stats?.samples?stats[item.target]:null;
  }
  else if(item.kind==='lap'){
    const completed=laps.completed||[];
    value=item.target==='current'?laps.elapsed_s:item.target==='last'?completed.at(-1)?.seconds:completed.length?Math.min(...completed.map(l=>l.seconds)):null;
  }else if(item.kind==='diagnostic'){
    value=data.diagnostics?.report?.readiness?.[item.target];unit=data.vehicle?.connected?'scan':'saved scan';
  }
  const text=item.kind==='signal'?signalText(item.id,value):item.kind==='lap'?lapTime(value):item.kind==='diagnostic'&&item.target==='mil'?typeof value==='boolean'?(value?'ON':'OFF'):'--':format(value,item.digits||0);
  return {value,unit,text:item.kind==='launch-target'&&Number.isFinite(value)?'~'+text:text};
}
function renderReadings(data){
  if(!data)return;
  discoverReadouts();
  for(const entry of readoutSlots.values()){
    // These defaults describe live race configuration/history, so restoring
    // must use today's target and lap summary rather than the first render.
    if(entry.defaultMetric==='timeDistance')entry.defaultTitle=data.race?.config?.distance_m===402.336?'¼ mile':`${data.race?.config?.distance_m} m`;
    if(entry.defaultMetric==='lapLast')entry.defaultUnit=`${data.race?.laps?.completed?.length||0} completed laps · manual`;
    if(entry.defaultMetric==='lapBest'){
      const laps=data.race?.laps;
      entry.defaultUnit=Number.isFinite(laps?.distance_m)?`${format(laps.distance_m)} m ${laps.distance_complete?'estimated':'partial'}`:'Distance unavailable';
    }
    const metric=data.readings?.overrides?.[entry.slot],item=readingMetric(metric);
    const changed=!!item;
    const displayMetric=item||readingMetric(entry.defaultMetric);
    entry.value.dataset.readingText=String(!!(displayMetric?.enum||displayMetric?.format||displayMetric?.kind==='diagnostic'&&displayMetric.target==='mil'));
    if(changed){
      const output=readoutValue(item,data);entry.value.textContent=output.text||'--';
      if(entry.title)entry.title.textContent=item.label;
      if(!entry.unit){entry.unit=document.createElement('span');entry.unit.className='readout-unit';entry.card.append(entry.unit);entry.createdUnit=true;}
      entry.unit.textContent=output.unit;entry.unit.hidden=false;
    }else if(entry.overridden){
      if(entry.title)entry.title.textContent=entry.defaultTitle;
      if(entry.unit){entry.unit.textContent=entry.defaultUnit;if(entry.createdUnit)entry.unit.hidden=true;}
    }
    for(const [extra,hidden] of entry.extras)extra.hidden=changed||hidden;
    if(!changed&&entry.defaultMetric&&!entry.value.dataset.signal&&!entry.value.dataset.raceReading){
      const output=readoutValue(readingMetric(entry.defaultMetric),data);
      entry.value.textContent=output.text||'--';
    }
    entry.overridden=changed;entry.card.dataset.readingCustom=String(changed);
    for(const element of [entry.title,entry.value,entry.unit]){
      if(!element)continue;
      element.style.removeProperty('font-size');
      if(element===entry.value&&entry.value.dataset.readingText==='true')element.style.setProperty('font-size','24px','important');
      if(element.getClientRects().length&&element.scrollWidth>element.clientWidth&&element.clientWidth>0){
        const size=parseFloat(getComputedStyle(element).fontSize);
        element.style.setProperty('font-size',`${Math.max(16,Math.floor(size*element.clientWidth/element.scrollWidth))}px`,'important');
      }
    }
  }
  renderReadoutSettings();
}
function renderReadoutSettings(){
  const form=$('readout-layout');if(!form||!state.data)return;
  const entries=[...readoutSlots.values()],old=form.elements.slot.value;
  const key=JSON.stringify(entries.map(e=>[e.slot,e.defaultTitle]));
  if(form.dataset.slots!==key){
    form.dataset.slots=key;form.elements.slot.replaceChildren(...entries.map(entry=>{
      const option=document.createElement('option');option.value=entry.slot;
      const page={vehicle:'Vehicle',race:'Race',diagnostics:'Diagnostics',navigation:'Navigation'}[entry.page]||entry.page;
      option.textContent=`${page} · ${entry.defaultTitle}`;return option;
    }));if(entries.some(e=>e.slot===old))form.elements.slot.value=old;
  }
  const catalog=readingCatalog(),catalogKey=JSON.stringify(catalog.map(i=>i.id));
  if(form.dataset.catalog!==catalogKey){
    form.dataset.catalog=catalogKey;const reset=document.createElement('option');reset.value='';reset.textContent='Default reading';
    form.elements.metric.replaceChildren(reset,...catalog.map(item=>{const option=document.createElement('option');option.value=item.id;option.textContent=`${item.group} · ${item.label}`;return option;}));
  }
  if(!readoutSettingsDraft)form.elements.metric.value=state.data.readings?.overrides?.[form.elements.slot.value]||'';
  form.querySelectorAll('select,button').forEach(el=>el.disabled=!state.online||readingSaving);syncPickers();
}
