(() => {
  const mix = document.getElementById('audioPlayer');
  const captions = window.LabMunkzCaptions;
  function displayMode(container, onChange) {
    container.querySelectorAll('[data-lyric-mode]').forEach(button => {
      button.addEventListener('click', () => {
        container.querySelectorAll('[data-lyric-mode]').forEach(other => other.setAttribute('aria-pressed', String(other === button)));
        onChange(button.dataset.lyricMode);
      });
    });
  }
  const publicData = document.getElementById('publishedLyrics');
  if (mix && publicData) {
    const words = JSON.parse(publicData.textContent);
    const reader = document.querySelector('[data-public-lyrics]');
    const cues = captions.group(words);
    let mode = 'karaoke';
    const draw = () => captions.draw(reader, cues, mix.currentTime, mode);
    displayMode(reader.closest('.lyric-public'), value => { mode = value; draw(); });
    mix.addEventListener('timeupdate', draw);
    draw();
  }
  const root = document.getElementById('lyricEditor');
  if (!root || !mix) return;
  const $ = id => document.getElementById(id);
  const base = root.dataset.state;
  const csrf = root.querySelector('[name=csrfmiddlewaretoken]').value;
  let words = [], revision = 0, dirty = false, duration = 0, loaded = false, busy = false;
  let undo = [], redo = [], selected = -1, stopAt = null, currentAudio = mix;
  let online = false;
  let cues = [], mode = 'karaoke';
  const clone = value => JSON.parse(JSON.stringify(value));
  const time = value => `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, '0')}`;
  const status = (text, error=false) => { $('lyricStatus').textContent = text; $('lyricStatus').classList.toggle('is-error', error); };
  function changed() { dirty = true; cues = captions.group(words); $('lyricRevision').textContent = `Revision ${revision} / unsaved changes`; status('Unsaved changes.'); }
  function checkpoint() { undo.push(clone(words)); if (undo.length > 30) undo.shift(); redo = []; }
  function controls() {
    root.querySelectorAll('input,select,button').forEach(el => { el.disabled = busy || !loaded; });
    if (loaded && !busy) $('lyricAudio').querySelector('[value=vocals]').disabled = !$('lyricVocalAudio').getAttribute('src');
    $('lyricUndo').disabled = busy || !undo.length;
    $('lyricRedo').disabled = busy || !redo.length;
    $('lyricGenerate').disabled = !loaded || busy || !online;
    $('lyricRender').disabled = !loaded || busy || !online || !words.length;
    $('lyricSave').disabled = !loaded || busy;
    $('lyricPublish').disabled = !loaded || busy || !words.length;
  }
  async function request(path='', payload) {
    const response = await fetch(base + path, {credentials:'same-origin', cache:'no-store',
      headers: payload ? {'Content-Type':'application/json', 'X-CSRFToken':csrf} : {},
      method: payload ? 'POST' : 'GET', body: payload ? JSON.stringify(payload) : undefined});
    if (response.redirected) throw new Error('Your session expired. Log in again; download your unsaved timing JSON first.');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not complete the request.');
    return data;
  }
  function button(icon, label, action) {
    const el = document.createElement('button'); el.type='button'; el.title=label; el.setAttribute('aria-label',label);
    const i = document.createElement('i'); i.className=`fas fa-${icon}`; i.setAttribute('aria-hidden','true'); el.append(i);
    el.addEventListener('click', action); return el;
  }
  function render() {
    const rows = document.createDocumentFragment();
    words.forEach((word, i) => {
      const row = document.createElement('tr'); row.dataset.index=i;
      for (const key of ['text','start','end']) {
        const td=document.createElement('td'), input=document.createElement('input');
        td.dataset.label=key==='text'?'Word / phrase':key==='start'?'Start (s)':'End (s)';
        input.type=key==='text'?'text':'number'; input.value=word[key];
        input.setAttribute('aria-label',`${key==='text'?'Word':key} ${i+1}`);
        if(key==='text') input.maxLength=120; else {input.min='0';input.max=String(duration);input.step='0.01';}
        let editing = false;
        input.addEventListener('focus',()=>{selected=i; editing=false;});
        const update = () => {
          const value = key==='text' ? input.value : Number(input.value);
          if (words[i][key] === value) return;
          if (!editing) { checkpoint(); editing=true; }
          words[i][key]=value; changed(); controls(); preview();
        };
        input.addEventListener('input', update);
        input.addEventListener('change', update);
        td.append(input);row.append(td);
      }
      const actions=document.createElement('td'), bar=document.createElement('div');bar.className='lyric-row-actions';
      bar.append(button('play',`Preview word ${i+1}`,()=>{selected=i; currentAudio.currentTime=word.start; stopAt=word.end; currentAudio.play().catch(()=>status('Audio could not start.',true));}),
        button('step-backward',`Set word ${i+1} start to current playback time`,()=>{checkpoint();word.start=Number(currentAudio.currentTime.toFixed(3));changed();render();}),
        button('step-forward',`Set word ${i+1} end to current playback time`,()=>{checkpoint();word.end=Number(currentAudio.currentTime.toFixed(3));changed();render();}),
        button('trash',`Delete word ${i+1}`,()=>{checkpoint();words.splice(i,1);changed();render();}));
      actions.append(bar);row.append(actions);rows.append(row);
    });
    cues=captions.group(words);$('lyricRows').replaceChildren(rows);$('lyricEmpty').hidden=words.length>0;controls();preview();
  }
  function preview() {
    const t=currentAudio.currentTime;
    const index=words.findIndex(w=>t>=w.start && t<w.end);
    captions.draw($('lyricPreviewText'),cues,t,mode);
    if(!words.length) $('lyricPreviewText').textContent='No timed lyrics yet';
    $('lyricClock').textContent=time(t);$('lyricSeek').value=t;
    [...$('lyricRows').children].forEach((row,i)=>row.classList.toggle('is-current',i===index));
  }
  displayMode(root, value => {mode=value;preview();});
  for(const audio of [mix,$('lyricVocalAudio')]) {
    audio.addEventListener('play',()=>{(audio===mix?$('lyricVocalAudio'):mix).pause();currentAudio=audio;$('lyricAudio').value=audio===mix?'mix':'vocals';$('lyricPlay').innerHTML='<i class="fas fa-pause" aria-hidden="true"></i>';$('lyricPlay').setAttribute('aria-label','Pause lyric preview');});
    audio.addEventListener('pause',()=>{if(audio===currentAudio){$('lyricPlay').innerHTML='<i class="fas fa-play" aria-hidden="true"></i>';$('lyricPlay').setAttribute('aria-label','Play lyric preview');}});
    audio.addEventListener('timeupdate',()=>{if(audio!==currentAudio)return;if(stopAt!==null&&audio.currentTime>=stopAt){audio.pause();stopAt=null;}preview();});
    audio.addEventListener('error',()=>status('Preview audio is unavailable.',true));
  }
  mix.addEventListener('loadedmetadata',()=>{duration=mix.duration;$('lyricSeek').max=duration;});
  $('lyricPlay').addEventListener('click',()=>{stopAt=null;if(currentAudio.paused)currentAudio.play().catch(()=>status('Audio could not start.',true));else currentAudio.pause();});
  $('lyricSeek').addEventListener('input',()=>{stopAt=null;currentAudio.currentTime=Number($('lyricSeek').value);preview();});
  $('lyricAudio').addEventListener('change',()=>{const position=currentAudio.currentTime;currentAudio.pause();currentAudio=$('lyricAudio').value==='vocals'?$('lyricVocalAudio'):mix;currentAudio.currentTime=position;stopAt=null;preview();});
  $('lyricAdd').addEventListener('click',()=>{
    const start=Math.min(currentAudio.currentTime,Math.max(0,duration-.1)); checkpoint();
    const word={text:'Word',start:Number(start.toFixed(3)),end:Number(Math.min(duration,start+.5).toFixed(3))};
    words.push(word);words.sort((a,b)=>a.start-b.start);selected=words.indexOf(word);changed();render();
    $('lyricRows').children[selected]?.querySelector('input').focus();
  });
  $('lyricUndo').addEventListener('click',()=>{redo.push(clone(words));words=undo.pop();changed();render();});
  $('lyricRedo').addEventListener('click',()=>{undo.push(clone(words));words=redo.pop();changed();render();});
  function validate() {
    let previous=0;
    for(const [i,w] of words.entries()) {
      if(!w.text.trim()||w.text.length>120||!Number.isFinite(w.start)||!Number.isFinite(w.end)||w.start<previous||w.end<=w.start||w.end>duration+.05) throw new Error(`Check row ${i+1}: text, start/end time, or overlap.`);
      previous=w.end;
    }
  }
  async function save() {
    validate();const data=await request('save/',{words,revision});revision=data.revision;dirty=false;
    $('lyricRevision').textContent=`Saved revision ${revision}`;status('Draft saved.');return data;
  }
  async function perform(action) {busy=true;controls();try{await action();}catch(e){status(e.message,true);}finally{busy=false;controls();}}
  $('lyricSave').addEventListener('click',()=>perform(save));
  $('lyricPublish').addEventListener('click',()=>perform(async()=>{
    if(!confirm('Publish these corrected lyrics on the public song page?'))return;
    if(dirty)await save();await request('publish/',{revision,publish:true});$('lyricUnpublish').hidden=false;status('Lyrics published.');
  }));
  $('lyricUnpublish').addEventListener('click',()=>perform(async()=>{if(!confirm('Remove public lyrics? Your draft will be kept.'))return;await request('publish/',{revision,publish:false});$('lyricUnpublish').hidden=true;status('Public lyrics removed.');}));
  async function queue(kind) {if(dirty)await save();await request('jobs/',{revision,kind,language:$('lyricLanguage').value});status('Processing job queued.');await refresh(false);}
  $('lyricGenerate').addEventListener('click',()=>perform(async()=>{if(confirm('Generate vocals, an instrumental, and timed lyrics on the processing computer? Saved lyrics will not be replaced automatically.'))await queue('transcribe');}));
  $('lyricRender').addEventListener('click',()=>perform(()=>queue($('lyricVideoKind').value)));
  $('lyricDownload').addEventListener('click',()=>{const blob=new Blob([JSON.stringify({version:1,duration,words},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='lyrics-timing.json';a.click();URL.revokeObjectURL(url);});
  $('lyricImport').addEventListener('change',()=>perform(async()=>{
    const file=$('lyricImport').files[0];if(!file)return;if(file.size>1500000)throw new Error('Timing JSON must be under 1.5 MB.');
    const data=JSON.parse(await file.text());let imported=data.words;
    if(Array.isArray(data))imported=data.flatMap(s=>s.words||[{text:s.text,start:s.start,end:s.end}]);
    if(!Array.isArray(imported)||imported.length>5000)throw new Error('Use word-timing JSON.');
    imported=imported.map(w=>({text:String(w.text??w.word??'').trim(),start:Number(w.start),end:Number(w.end)}));
    if(words.length&&!confirm('Replace this draft with the imported timing? You can undo this change.'))return;
    checkpoint();words=imported;changed();render();status('Imported into the draft. Review timing before saving.');
  }));
  function showJobs(jobs) {
    const nodes=jobs.map(job=>{
      const row=document.createElement('div');row.className='lyric-job';const label=document.createElement('span');
      label.textContent=`${job.kind} / ${job.status} / revision ${job.revision}${job.error?' / '+job.error:''}`;row.append(label);
      if(['queued','processing'].includes(job.status)) {const cancel=button('stop','Cancel processing',()=>perform(async()=>{await request(`cancel/${job.id}/`,{revision});await refresh(false);}));row.append(cancel);}
      if(job.status==='ready'&&job.has_result){const apply=document.createElement('button');apply.type='button';apply.textContent='Use generated lyrics';apply.addEventListener('click',()=>perform(async()=>{
        if(words.length&&!confirm('Replace the current draft with this generated transcript? You can undo before saving.'))return;
        const data=await request(`generated/${job.id}/`);checkpoint();words=clone(data.words);changed();render();status('Generated lyrics loaded for review. Save when ready.');
      }));row.append(apply);}
      if(job.has_video){const a=document.createElement('a');a.href=base+`video/${job.id}/`;a.textContent='Download MP4';row.append(a);}return row;
    });$('lyricJobs').replaceChildren(...nodes);
  }
  async function refresh(initial=false) {
    const data=await request();online=data.worker_online;
    $('lyricWorker').textContent=online?'Your helper is ready':'Your helper is offline / editing available';
    $('lyricAudio').querySelector('[value=vocals]').disabled=!data.has_vocals;
    if(data.has_vocals&&!$('lyricVocalAudio').getAttribute('src'))$('lyricVocalAudio').src=base+'vocals/';
    if(initial){words=data.words;revision=data.revision;duration=data.duration||mix.duration||0;loaded=true;$('lyricSeek').max=duration;$('lyricRevision').textContent=`Revision ${revision}`;render();status(data.stale?'The source song changed. Your previous draft is preserved.':'Private draft.');}
    $('lyricUnpublish').hidden=!data.published;showJobs(data.jobs);controls();
  }
  window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});
  controls();refresh(true).catch(e=>status(e.message,true));
  setInterval(()=>{if(!document.hidden&&!busy)refresh(false).catch(()=>{});},10000);
})();
