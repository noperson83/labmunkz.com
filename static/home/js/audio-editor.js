import WaveSurfer from '../../vendor/wavesurfer-8.0.5/wavesurfer.esm.js';
import RegionsPlugin from '../../vendor/wavesurfer-8.0.5/regions.esm.js';

const dataNode = document.getElementById('audioEditorData');
if (dataNode) startEditor(JSON.parse(dataNode.textContent));

function startEditor(data) {
  const el = id => document.getElementById(id);
  const effects = {bleep:'Bleep', low_bleep:'Low bleep', reverse:'Reverse', mute:'Mute', noise:'Pink noise', custom:'Uploaded sound'};
  const regions = RegionsPlugin.create();
  const wave = WaveSurfer.create({container:el('aeWaveform'), height:144, waveColor:'#b8bba6',
    progressColor:'#e8b563', cursorColor:'#fff2cd', normalize:true, plugins:[regions],
    dragToSeek:true, autoScroll:true, autoCenter:true});
  let items = [], undo = [], syncing = false, ready = false, busy = false;
  let currentJob = null, renderedSignature = null, stopAt = null, previewStopAt = null, sampleUrl = null;
  const preview = el('aePreview');
  const signature = () => JSON.stringify(items.map(({start,end,effect,gain})=>({start,end,effect,gain}))) +
    Array.from(el('aeSample').files).map(f=>`${f.name}:${f.size}:${f.lastModified}`).join();
  const status = (message, error=false) => {el('aeStatus').textContent=message; el('aeStatus').dataset.error=String(error);};
  const snapshot = () => {undo.push(structuredClone(items)); if(undo.length>50) undo.shift();};
  const buttonState = () => {
    el('aeRender').disabled=!ready || busy || !items.length;
    el('aePublish').disabled=!data.can_publish || busy || currentJob?.status!=='ready' || renderedSignature!==signature();
    el('aeDownload').hidden=!currentJob || !['ready','published'].includes(currentJob.status) || renderedSignature!==signature();
    el('aeUndo').disabled=!undo.length;
    el('aeCount').textContent=String(items.length);
  };
  const dirty = () => {buttonState(); if(currentJob && renderedSignature!==signature()) status('Edits changed. Render a new preview before publishing.');};
  const formatTime = seconds => `${Math.floor(seconds/60)}:${(seconds%60).toFixed(2).padStart(5,'0')}`;

  function syncRegions() {
    syncing=true;
    regions.clearRegions();
    items.forEach((item,index)=>regions.addRegion({id:item.id, start:item.start, end:item.end,
      content:String(index+1), color:'#e8b56355', minLength:0.02, maxLength:30}));
    syncing=false;
  }
  function iconButton(icon,label,action,className='') {
    const button=document.createElement('button');
    button.type='button'; button.title=label; button.setAttribute('aria-label',label); button.className=className;
    const i=document.createElement('i'); i.className=`fas fa-${icon}`; i.setAttribute('aria-hidden','true');
    button.append(i); button.addEventListener('click',action); return button;
  }
  function renderRows() {
    const rows=el('aeRows'); rows.replaceChildren();
    items.forEach((item,index)=>{
      const row=document.createElement('div'); row.className='ae-row'; row.dataset.id=item.id;
      const number=document.createElement('span'); number.className='ae-row-number'; number.textContent=String(index+1); row.append(number);
      for(const [key,title] of [['start','Start (s)'],['end','End (s)']]) {
        const label=document.createElement('label'); label.textContent=title;
        const input=document.createElement('input'); input.type='number'; input.min='0'; input.max=String(data.duration); input.step='0.01'; input.value=item[key].toFixed(3);
        input.setAttribute('aria-label',`${title}, section ${index+1}`);
        input.addEventListener('change',()=>{
          const value=Number(input.value), other=key==='start'?item.end:item.start;
          if(!Number.isFinite(value) || value<0 || value>data.duration || (key==='start'?value>=other:value<=other) || Math.abs(value-other)>30) {
            input.value=item[key].toFixed(3); status('Sections must be 0.02 to 30 seconds within the song.',true); return;
          }
          snapshot(); item[key]=value; syncRegions(); dirty();
        }); label.append(input); row.append(label);
      }
      const label=document.createElement('label'); label.textContent='Effect';
      const select=document.createElement('select'); select.setAttribute('aria-label',`Effect, section ${index+1}`);
      Object.entries(effects).forEach(([value,text])=>{const option=document.createElement('option');option.value=value;option.textContent=text;select.append(option);});
      select.value=item.effect; select.addEventListener('change',()=>{snapshot();item.effect=select.value;dirty();});label.append(select);row.append(label);
      const level=document.createElement('label'); level.textContent='Effect level';
      const gain=document.createElement('input');gain.type='range';gain.min='0';gain.max='1';gain.step='0.05';gain.value=item.gain;
      gain.setAttribute('aria-label',`Effect level, section ${index+1}`);
      gain.addEventListener('change',()=>{snapshot();item.gain=Number(gain.value);dirty();});level.append(gain);row.append(level);
      row.append(iconButton('play',`Audition section ${index+1}`,()=>{
        if(currentJob?.status==='ready' && renderedSignature===signature()) {
          wave.pause();previewStopAt=Math.min(data.duration,item.end+0.5);preview.currentTime=Math.max(0,item.start-0.5);
          preview.play().catch(e=>status(e.message,true));
        } else {
          preview.pause();stopAt=Math.min(data.duration,item.end+0.5);wave.setTime(Math.max(0,item.start-0.5));wave.play().catch(e=>status(e.message,true));
        }
      },'ae-audition'));
      row.append(iconButton('trash',`Remove section ${index+1}`,()=>{snapshot();items=items.filter(v=>v.id!==item.id);syncRegions();renderRows();dirty();},'ae-delete'));
      rows.append(row);
    }); buttonState();
  }

  regions.on('region-created',region=>{
    if(syncing) return;
    if(items.length>=80) {region.remove();status('The limit is 80 sections per preview.',true);return;}
    snapshot();items.push({id:region.id,start:region.start,end:region.end,effect:'bleep',gain:0.6});
    renderRows();dirty();
  });
  regions.on('region-updated',region=>{
    if(syncing) return;
    const item=items.find(v=>v.id===region.id);if(!item)return;
    snapshot();item.start=region.start;item.end=region.end;renderRows();dirty();
  });
  regions.on('region-clicked',(region,event)=>{event.stopPropagation();wave.setTime(region.start);});
  wave.on('timeupdate',time=>{el('aeTime').textContent=formatTime(time);if(stopAt!==null&&time>=stopAt){wave.pause();stopAt=null;}});
  wave.on('play',()=>{preview.pause();el('aePlay').querySelector('i').className='fas fa-pause';});
  wave.on('pause',()=>{el('aePlay').querySelector('i').className='fas fa-play';});
  wave.on('error',()=>status('Audio could not load. Reload the page or check your login.',true));
  preview.addEventListener('play',()=>wave.pause());
  preview.addEventListener('timeupdate',()=>{if(previewStopAt!==null&&preview.currentTime>=previewStopAt){preview.pause();previewStopAt=null;}});
  el('aePlay').addEventListener('click',()=>{stopAt=null;wave.playPause().catch(e=>status(e.message,true));});
  el('aeZoom').addEventListener('input',e=>wave.zoom(Number(e.target.value)));
  el('aeVolume').addEventListener('input',e=>wave.setVolume(Number(e.target.value)));
  el('aeAdd').addEventListener('click',()=>{
    const start=Math.min(wave.getCurrentTime(), data.duration-0.1);
    regions.addRegion({start,end:Math.min(data.duration,start+0.4),color:'#e8b56355',minLength:0.02,maxLength:30});
  });
  el('aeUndo').addEventListener('click',()=>{if(!undo.length)return;items=undo.pop();syncRegions();renderRows();dirty();});
  el('aeSample').addEventListener('change',()=>{
    if(sampleUrl)URL.revokeObjectURL(sampleUrl);
    const file=el('aeSample').files[0];
    if(file&&file.size>8*1024*1024){el('aeSample').value='';status('Replacement sounds must be under 8 MB.',true);}
    const chosen=el('aeSample').files[0];el('aeSamplePreview').hidden=!chosen;
    if(chosen){sampleUrl=URL.createObjectURL(chosen);el('aeSamplePreview').src=sampleUrl;}dirty();
  });
  el('aeSamplePreview').addEventListener('play',()=>{wave.pause();preview.pause();});

  async function request(url,body) {
    const response=await fetch(url,{method:body?'POST':'GET',credentials:'same-origin',cache:'no-store',
      headers:body?{'X-CSRFToken':el('aeCsrf').querySelector('input').value}:{},body});
    if(response.redirected || !response.headers.get('content-type')?.includes('application/json')) throw new Error('Your session may have expired. Reload and sign in again.');
    const value=await response.json();if(!response.ok)throw new Error(value.error||'The request failed.');return value;
  }
  function showPreview(job, sig) {
    currentJob=job;renderedSignature=sig;preview.src=job.preview_url;preview.hidden=false;
    el('aeDownload').href=job.download_url;
    status(renderedSignature===signature()?'Preview ready.':'Preview ready; your newer edits are not in this version.');buttonState();
  }
  async function followJob(job,sig) {
    busy=true;buttonState();
    try {
      for(let tries=0;tries<480;tries++) {
        currentJob=job;
        if(job.status==='ready'){showPreview(job,sig);return;}
        if(job.status==='published'){status('Published. Opening the song...');window.location.assign(data.detail_url);return;}
        if(job.status==='failed')throw new Error(job.error||'The edit failed.');
        status(job.status==='publishing'?'Publishing the edited song...':job.status==='queued'?'Preview queued...':'Rendering preview...');
        await new Promise(resolve=>setTimeout(resolve,2000));job=await request(job.status_url);
      }throw new Error('The job is still running. Reload to check its status.');
    } catch(error){status(error.message,true);} finally{busy=false;buttonState();}
  }
  el('aeRender').addEventListener('click',async()=>{
    const sorted=[...items].sort((a,b)=>a.start-b.start);
    if(sorted.some((v,i)=>i&&v.start<sorted[i-1].end)){status('Sections cannot overlap.',true);return;}
    if(items.some(v=>v.effect==='custom')&&!el('aeSample').files[0]){status('Choose a replacement sound for the custom sections.',true);return;}
    busy=true;buttonState();wave.pause();preview.pause();status('Preparing preview...');
    const sig=signature(), body=new FormData();body.set('regions',JSON.stringify(items));body.set('source_name',data.source_name);
    if(el('aeSample').files[0])body.set('sound',el('aeSample').files[0]);
    try {await followJob(await request(data.render_url,body),sig);}catch(error){status(error.message,true);}finally{busy=false;buttonState();}
  });
  const dialog=el('aeConfirm');
  el('aePublish').addEventListener('click',()=>{el('aeReviewed').checked=false;el('aeConfirmPublish').disabled=true;dialog.returnValue='cancel';dialog.showModal();});
  el('aeReviewed').addEventListener('change',()=>{el('aeConfirmPublish').disabled=!el('aeReviewed').checked;});
  dialog.addEventListener('close',async()=>{
    if(!data.can_publish||dialog.returnValue!=='publish'||!el('aeReviewed').checked||!currentJob||renderedSignature!==signature())return;
    busy=true;buttonState();const body=new FormData();body.set('confirm','publish');
    try{await followJob(await request(currentJob.publish_url,body),renderedSignature);}catch(error){status(error.message,true);}finally{busy=false;buttonState();}
  });
  for(const job of data.jobs) {
    const li=document.createElement('li'),text=document.createElement('span');
    text.textContent=`${new Date(job.created).toLocaleString()} - ${job.status}`;li.append(text);
    if(['ready','queued','rendering','publishing','published'].includes(job.status)){
      const button=document.createElement('button');button.type='button';button.textContent=job.status==='published'?'Open version':'Open draft';button.addEventListener('click',()=>{
        if(busy||!ready)return;snapshot();items=job.regions.map(v=>({...v,id:crypto.randomUUID()}));syncRegions();renderRows();
        el('aeSample').value='';el('aeSamplePreview').pause();el('aeSamplePreview').hidden=true;
        if(job.status==='published')showPreview(job,signature());else followJob(job,signature());
      });li.append(button);
    }el('aeHistory').append(li);
  }
  if(!data.jobs.length)el('aeHistory').textContent='No saved versions.';
  el('aeHidden')?.addEventListener('change',async event=>{
    const checkbox=event.target, desired=checkbox.checked;
    checkbox.disabled=true;
    const body=new FormData();body.set('hidden',String(desired));
    try {
      const result=await request(data.visibility_url,body);
      checkbox.checked=result.hidden;
      el('aeVisibilityStatus').textContent=result.hidden?'Not in public playlists':'In public playlists';
    } catch(error) {
      checkbox.checked=!desired;el('aeVisibilityStatus').textContent=error.message;
    } finally {checkbox.disabled=false;}
  });
  wave.setVolume(0.8);
  wave.load(data.source, data.peaks.length?[data.peaks]:undefined, data.duration).then(()=>{
    ready=true;el('aePlay').disabled=false;el('aeAdd').disabled=false;el('aeZoom').disabled=false;
    regions.enableDragSelection({color:'#e8b56355',minLength:0.02,maxLength:30});
    status('Ready.');buttonState();
  }).catch(()=>status('Audio could not load. Reload the page or check your login.',true));
}
