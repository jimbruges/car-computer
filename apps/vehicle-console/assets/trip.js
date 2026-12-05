'use strict';
const TRIP_SCALES={speedKph:[0,200],rpm:[0,8000],coolantC:[-40,150],iatC:[-40,150],ambientC:[-40,60],batteryV:[0,18],fuelPct:[0,100],throttlePct:[0,100],gear:[0,8]};
let tripResetBusy=false;
function tripDuration(seconds){
  const minutes=Math.floor(Math.max(0,seconds||0)/60);
  return `${String(Math.floor(minutes/60)).padStart(2,'0')}:${String(minutes%60).padStart(2,'0')}`;
}
function initTrip(){
  const dialog=document.getElementById('trip-dialog');
  document.getElementById('trip-reset').addEventListener('click',()=>{dialog.hidden=false;document.getElementById('trip-cancel').focus();});
  document.getElementById('trip-cancel').addEventListener('click',()=>{dialog.hidden=true;document.getElementById('trip-reset').focus();});
  document.getElementById('trip-confirm').addEventListener('click',async()=>{
    if(tripResetBusy)return;tripResetBusy=true;document.getElementById('trip-confirm').disabled=true;
    try{await requestAction('trip_reset');await pollRaceState();dialog.hidden=true;toast('New trip started.');}
    catch(error){toast(error.message);}
    finally{tripResetBusy=false;document.getElementById('trip-confirm').disabled=!state.online;}
  });
}
function renderTrip(data){
  for(const item of data.vehicle?.catalog||[])if(item.scale)TRIP_SCALES[item.id]=item.scale;
  const trip=data.trip;
  document.getElementById('trip-clock').textContent=tripDuration(trip?.elapsed_s);
  document.getElementById('trip-reset').disabled=!state.online||!trip||tripResetBusy;
  document.getElementById('trip-confirm').disabled=!state.online||!trip||tripResetBusy;
  // Only visit graph/summary fields actually present in this window. The OBD
  // catalog can grow without adding hundreds of DOM queries to every refresh.
  const shown=new Set([...document.querySelectorAll('[data-trip-summary],[data-trip-graph]')].map(el=>el.dataset.tripSummary||el.dataset.tripGraph));
  for(const name of shown){
    const scale=TRIP_SCALES[name]||[0,100];
    const stats=trip?.vehicle?.[name],item=readingMetric(name),digits=item?.digits||0;
    const minimum=name==='batteryV'||name==='fuelPct',peak=stats?.[minimum?'min':'max'];
    const caption=name==='gear'?'Current gear · no trip average':item?.summary===false?'Status / counter · no average':stats?.samples?`AVG ${format(stats.average,digits)} / ${minimum?'MIN':'MAX'} ${format(peak,digits)}`:'No trip samples';
    document.querySelectorAll(`[data-trip-summary="${name}"]`).forEach(el=>el.textContent=caption);
    document.querySelectorAll(`[data-trip-graph="${name}"]`).forEach(graph=>{
      const dynamicMax=name==='rpm'&&graph.id?(data.race?.config?.shift_rpm||8000):scale[1];
      const low=graph.id?Number(graph.getAttribute('aria-valuemin')):scale[0],high=Math.max(dynamicMax,stats?.max||0,data.signals[name]?.value||0);
      const position=value=>Math.max(0,Math.min(100,(value-low)/(high-low)*100));
      for(const [selector,value] of [['.trip-average',stats?.average],['.trip-peak',peak]]){
        const marker=graph.querySelector(selector);marker.hidden=!Number.isFinite(value);
        if(!marker.hidden)marker.style.left=`${position(value)}%`;
      }
      if(graph.classList.contains('trip-graph')){
        const current=data.signals[name]?.value;
        graph.firstElementChild.style.width=`${Number.isFinite(current)?position(current):0}%`;
      }
      graph.setAttribute('aria-description',`${caption}; scale ${low} to ${high} ${data.signals[name]?.unit||''}`);
      graph.title=caption;graph.setAttribute('role','meter');graph.setAttribute('aria-valuemin',low);graph.setAttribute('aria-valuemax',high);
      const current=data.signals[name]?.value;
      if(Number.isFinite(current))graph.setAttribute('aria-valuenow',Math.max(low,Math.min(high,current)));else graph.removeAttribute('aria-valuenow');
    });
  }
  for(const name of ['forward','left','up']){
    const stats=trip?.g?.[name];
    document.querySelector(`[data-g-average="${name}"]`).textContent=`Avg abs ${format(stats?.average_abs,2)}`;
    document.querySelector(`[data-g-peak="${name}"]`).textContent=`Peak ${format(stats?.peak_abs,2)}`;
  }
}
