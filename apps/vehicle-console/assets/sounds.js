'use strict';
const BUTTON_SOUNDS=[
  {id:'off',name:'Off'},
  {id:'soft',name:'Soft click'},
  {id:'lcd',name:'LCD beep'},
  {id:'chime',name:'Twin chime'}
];
let feedback={sound:'soft',volume:25},feedbackSaving=false,feedbackEditing=false;
let clickAudio=null,clickSource=null,lastClickAt=-Infinity;
const clickBuffers=new Map();
function feedbackName(){return BUTTON_SOUNDS.find(sound=>sound.id===feedback.sound)?.name||'Off';}
function clickBuffer(context,name){
  if(clickBuffers.has(name))return clickBuffers.get(name);
  const rate=context.sampleRate,duration={soft:.065,lcd:.100,chime:.190}[name];
  if(!duration)return null;
  const buffer=context.createBuffer(1,Math.ceil(rate*duration),rate),data=buffer.getChannelData(0);
  let seed=731,peak=0;
  for(let i=0;i<data.length;i++){
    const t=i/rate;
    let value=0;
    if(name==='soft'){
      seed=(Math.imul(seed,1664525)+1013904223)>>>0;
      const noise=seed/4294967296*2-1;
      // A rounded, tonal click survives the small display speakers; the old
      // mostly-noise transient decayed before it became clearly audible.
      value=(.9*Math.sin(2*Math.PI*1350*t)+.1*noise)*Math.exp(-t*24);
    }else if(name==='lcd'){
      value=Math.sin(2*Math.PI*1600*t)+.12*Math.sin(2*Math.PI*4800*t);
    }else{
      const local=t<.080?t:t-.110;
      if(local>=0&&local<.080)value=Math.sin(2*Math.PI*(t<.080?1050:1400)*local)*Math.min(1,local/.004,(.080-local)/.008);
    }
    // Rounded attack/release avoids an electrical pop at either endpoint.
    const envelope=Math.min(1,t/.002,(duration-t)/.004);
    data[i]=value*envelope;peak=Math.max(peak,Math.abs(data[i]));
  }
  // Use the slider's full range: 100% approaches full digital level without
  // clipping. No hidden per-sound attenuation or gain above full scale.
  if(peak>0)for(let i=0;i<data.length;i++)data[i]*=.92/peak;
  clickBuffers.set(name,buffer);
  return buffer;
}
async function playButtonSound(name=feedback.sound,volume=feedback.volume){
  if(name==='off'||volume<=0)return false;
  const requested=performance.now();
  if(requested-lastClickAt<35)return false;
  lastClickAt=requested;
  try{
    const Audio=window.AudioContext||window.webkitAudioContext;
    if(!Audio)throw Error('Audio unavailable');
    if(!clickAudio||clickAudio.state==='closed'){clickAudio=new Audio({latencyHint:'interactive'});clickBuffers.clear();}
    const buffer=clickBuffer(clickAudio,name);if(!buffer)return false;
    if(clickAudio.state==='suspended')await clickAudio.resume();
    // Never queue old clicks after a delayed audio-device wake-up.
    if(clickAudio.state!=='running'||performance.now()-requested>200)return false;
    if(clickSource){try{clickSource.stop();}catch{}}
    const source=clickAudio.createBufferSource(),gain=clickAudio.createGain();
    source.buffer=buffer;gain.gain.value=Math.max(0,Math.min(100,volume))/100;
    source.connect(gain);gain.connect(clickAudio.destination);clickSource=source;
    source.onended=()=>{source.disconnect();gain.disconnect();if(clickSource===source)clickSource=null;};
    source.start();return true;
  }catch{return false;}
}
function renderFeedback(data){
  if(!feedbackSaving&&!feedbackEditing&&data?.feedback&&BUTTON_SOUNDS.some(sound=>sound.id===data.feedback.sound)){
    if(feedback.sound!==data.feedback.sound||feedback.volume!==data.feedback.volume)document.getElementById('sound-status').textContent=`${BUTTON_SOUNDS.find(sound=>sound.id===data.feedback.sound).name} · saved on this board`;
    feedback={...data.feedback};
  }
  document.querySelectorAll('[data-button-sound]').forEach(button=>{
    button.setAttribute('aria-pressed',String(button.dataset.buttonSound===feedback.sound));
    button.disabled=!state.online||feedbackSaving;
  });
  const slider=document.getElementById('sound-volume');slider.disabled=!state.online||feedbackSaving;
  if(!feedbackEditing)slider.value=feedback.volume;
  document.getElementById('sound-volume-value').textContent=`${slider.value}%`;
  document.getElementById('sound-preview').disabled=feedback.sound==='off'||Number(slider.value)===0;
  const audio=data?.settings?.audio;
  document.getElementById('sound-output-status').textContent=!state.online?'Console offline · sound preference will be available when it reconnects.':audio?.default==='auto_null'?'No speaker output detected. Check display audio or connect a Bluetooth receiver in Audio output.':'';
}
async function saveFeedback(next){
  if(feedbackSaving)return;
  const previous={...(state.data?.feedback||feedback)};
  feedbackSaving=true;feedback={...next};renderFeedback(state.data);
  document.getElementById('sound-status').textContent='Saving button sound…';
  try{
    feedback=await requestAction('feedback',next);
    if(state.data)state.data.feedback={...feedback};
    document.getElementById('sound-status').textContent=`${feedbackName()} · saved on this board`;
  }catch(error){
    feedback=previous;document.getElementById('sound-status').textContent='Could not save. Reconnect and try again.';toast(error.message);
  }finally{feedbackSaving=false;renderFeedback(state.data);}
}
function initFeedback(){
  const container=document.getElementById('button-sounds');
  BUTTON_SOUNDS.forEach(sound=>{
    const button=document.createElement('button');button.type='button';button.textContent=sound.name;button.dataset.buttonSound=sound.id;
    button.addEventListener('click',()=>{
      playButtonSound(sound.id,feedback.volume);
      saveFeedback({sound:sound.id,volume:feedback.volume});
    });container.append(button);
  });
  const slider=document.getElementById('sound-volume');
  slider.addEventListener('input',()=>{feedbackEditing=true;feedback.volume=Number(slider.value);document.getElementById('sound-volume-value').textContent=`${slider.value}%`;document.getElementById('sound-preview').disabled=feedback.sound==='off'||Number(slider.value)===0;});
  slider.addEventListener('change',()=>{feedbackEditing=false;playButtonSound(feedback.sound,Number(slider.value));saveFeedback({sound:feedback.sound,volume:Number(slider.value)});});
  document.getElementById('sound-preview').addEventListener('click',async()=>{
    const played=await playButtonSound(feedback.sound,Number(slider.value));
    document.getElementById('sound-status').textContent=played?`${feedbackName()} preview · check the audio output and volume`:'No preview. Check this device’s audio output, then tap again.';
  });
  // Capture before a control's handler disables it; dynamic pickers/keypads
  // and keyboard activation get one sound, without synthetic polling clicks.
  document.addEventListener('click',event=>{
    const control=event.target.closest?.('button,a');
    if(event.isTrusted&&control&&!control.matches(':disabled,[aria-disabled="true"],[data-button-sound],#sound-preview'))playButtonSound();
  },true);
  renderFeedback(state.data);
  window.addEventListener('pagehide',()=>{if(clickAudio)clickAudio.close().catch(()=>{});});
}
