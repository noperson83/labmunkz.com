const audioPlayer = document.getElementById('audioPlayer');
const playlist = document.getElementById('playlist');

if (audioPlayer && playlist) {
  const playPauseBtn = document.getElementById('legacyPlayPauseBtn');
  const startStopBtn = document.getElementById('legacyStartStopBtn');
  const prevBtn = document.getElementById('legacyPrevBtn');
  const nextBtn = document.getElementById('legacyNextBtn');
  const seekBar = document.getElementById('seekBar');
  const volumeBar = document.getElementById('volumeBar');
  const cassetteVolumeBar = document.getElementById('cassetteVolumeBar');
  const channelBAudio = document.getElementById('channelBAudio');
  const channelATitle = document.getElementById('channelATitle');
  const channelBTitle = document.getElementById('channelBTitle');
  const channelALevel = document.getElementById('channelALevel');
  const channelBLevel = document.getElementById('channelBLevel');
  const channelAGain = document.getElementById('channelAGain');
  const channelBGain = document.getElementById('channelBGain');
  const crossfader = document.getElementById('crossfader');
  const mixerSongTitle = document.getElementById('mixerSongTitle');
  const midiOctaveValue = document.getElementById('midiOctaveValue');
  const midiOctaveDown = document.getElementById('midiOctaveDown');
  const midiOctaveUp = document.getElementById('midiOctaveUp');
  const midiDeviceConnect = document.getElementById('midiDeviceConnect');
  const midiDeviceStatus = document.getElementById('midiDeviceStatus');
  const midiPads = [...document.querySelectorAll('[data-drum]')];
  const mixerMeters = [...document.querySelectorAll('.mixer-meter')];
  const channelBPlayBtn = document.getElementById('channelBPlayBtn');
  const channelBPrevBtn = document.getElementById('channelBPrevBtn');
  const channelBNextBtn = document.getElementById('channelBNextBtn');
  const channelAStopBtn = document.getElementById('channelAStopBtn');
  const channelBStopBtn = document.getElementById('channelBStopBtn');
  const currentTime = document.getElementById('currentTime');
  const duration = document.getElementById('duration');
  const songTitle = document.getElementById('songTitle');
  const songTitle2 = document.getElementById('songTitle2');
  const songAlbum = document.getElementById('songAlbum');
  const songArtist = document.getElementById('songArtist');
  const searchInput = document.getElementById('searchInput');
  const listenPlay = document.getElementById('listenPlay');
  const listenSeek = document.getElementById('listenSeek');
  const listenVolume = document.getElementById('listenVolume');
  const listenMute = document.getElementById('listenMute');
  const listenStatus = document.getElementById('listenStatus');
  const studioToggle = document.getElementById('studioToggle');
  const studioTools = document.getElementById('studioTools');
  const songArts = [...document.querySelectorAll('.song-art')];
  const playlistItems = [...playlist.querySelectorAll('li[data-src]')];
  const playlistPrev = document.getElementById('playlistPrev');
  const playlistNext = document.getElementById('playlistNext');
  const playlistPageStatus = document.getElementById('playlistPageStatus');
  const playlistPageSize = 24;
  let playlistPage = 0;
  let filteredItems = playlistItems;
  let lastStudioMode = 'original';
  const originalArt = document.querySelector('.player-visual--original .image-back');
  const leftDeck = null;
  const leftDeckTitle = null;
  const cassetteVisual = document.querySelector('.player-visual--cassette');
  const cassetteShell = cassetteVisual?.querySelector('.cassette-shell');
  const cassettePrevBtn = document.getElementById('cassettePrevBtn');
  const cassetteStopBtn = document.getElementById('cassetteStopBtn');
  const cassettePlayBtn = document.getElementById('cassettePlayBtn');
  const cassetteNextBtn = document.getElementById('cassetteNextBtn');
  const cassetteTrackTitle = cassetteVisual?.querySelector('.cassette-track-title');
  const cassetteTrackMeta = cassetteVisual?.querySelector('.cassette-track-meta');
  const cassetteTrackCode = cassetteVisual?.querySelector('.cassette-track-code');
  const ogTrackTitle = document.querySelector('.og-track-title');
  const ogTrackMeta = document.querySelector('.og-track-meta');
  const djPlayButtons = [...document.querySelectorAll('.dj-play')];
  const djPrevButtons = [...document.querySelectorAll('.dj-prev')];
  const djNextButtons = [...document.querySelectorAll('.dj-next')];
  const djSeekBars = [...document.querySelectorAll('.dj-seek')];
  const djCrossfader = document.getElementById('djCrossfader');
  const djTrackTitles = [...document.querySelectorAll('.dj-track-title')];
  const djTrackTimes = [...document.querySelectorAll('.dj-current-time')];
  const djDurations = [...document.querySelectorAll('.dj-duration')];
  const djVisual = document.querySelector('.player-visual--dj');
  const djDeckBAudio = document.getElementById('djDeckBAudio');
  const djCueNext = document.getElementById('djCueNext');
  const djAutoBlend = document.getElementById('djAutoBlend');
  const djDeckBArt = document.querySelector('.dj-deck-art-b');
  const djDeckBTitle = document.querySelector('.dj-deck--right .dj-track-title');
  const sharedMixer = document.querySelector('.player-visual--original .two-channel-mixer');
  const sharedMixerHome = sharedMixer?.parentElement;
  const djMixerSlot = document.querySelector('.dj-mixer-slot');
  const mixerChannelLabels = [...document.querySelectorAll('.mixer-strip-label')];
  let djDeckBTrack = playlistItems.length > 1 ? 1 : 0;
  let autoBlendEnabled = false;
  let autoBlendStarted = false;
  let currentMode = 'original';
  let currentTrack = 0;
  let channelBTrack = playlistItems.length > 1 ? 1 : 0;
  let midiOctave = 4;
  let midiContext;
  let midiGain;
  let currentRotation = 0;
  let animationFrameId;
  let midiPulse = 0;
  let midiAccess;
  let audioGraphContext;
  let deckAAnalyser;
  let deckBAnalyser;
  let deckAData;
  let deckBData;
  const externalMidiNotes = new Map();

  const getDJDeck = deck => document.querySelector(`.dj-deck--${deck}`);

  function updateDJDeckReadout(deck, media) {
    const root = getDJDeck(deck);
    if (!root || !media) return;
    const current = Number.isFinite(media.currentTime) ? media.currentTime : 0;
    const total = Number.isFinite(media.duration) ? media.duration : 0;
    const currentLabel = root.querySelector('.dj-current-time');
    const durationLabel = root.querySelector('.dj-duration');
    const seek = root.querySelector('.dj-seek');
    if (currentLabel) currentLabel.textContent = formatTime(current);
    if (durationLabel) durationLabel.textContent = formatTime(total);
    if (seek) {
      seek.max = total;
      seek.value = Math.min(current, total || current);
    }
  }

  const formatTime = seconds => {
    const minutes = Math.floor(seconds / 60);
    const remainder = Math.floor(seconds % 60);
    return `${minutes}:${remainder < 10 ? '0' : ''}${remainder}`;
  };

  function updateMotion() {
    cancelAnimationFrame(animationFrameId);
    const playing = !audioPlayer.paused;
    cassetteVisual?.classList.toggle('is-playing', playing);
    leftDeck?.classList.toggle('is-playing', playing);
    originalArt?.classList.toggle('is-playing', playing);
    document.querySelector('.dj-deck--left')?.classList.toggle('is-playing', playing);
    document.querySelector('.dj-deck--right')?.classList.toggle('is-playing', djDeckBAudio ? !djDeckBAudio.paused : false);
    djVisual?.classList.toggle('is-playing', playing || (djDeckBAudio ? !djDeckBAudio.paused : false));
    if (playing && originalArt && currentMode === 'original' && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      animationFrameId = requestAnimationFrame(updateMotion);
    }
  }

  function updateMetadata() {
    if (!('mediaSession' in navigator)) return;
    navigator.mediaSession.metadata = new MediaMetadata({
      title: songTitle.textContent,
      artist: songArtist.textContent,
      album: songAlbum.textContent,
      artwork: songArts[0]?.src ? [{ src: songArts[0].src, sizes: '512x512', type: 'image/jpeg' }] : []
    });
  }

  function updateArtwork(source) {
    if (!source || !songArts.length || source === songArts[0].getAttribute('src')) return;
    const preload = new Image();
    preload.onload = () => {
      const selected = playlistItems[currentTrack];
      if (source !== (selected?.dataset.art || selected?.getAttribute('songArt'))) return;
      songArts.forEach(image => {
        image.src = preload.src;
        image.removeAttribute('data-art-error');
      });
      updateMetadata();
    };
    preload.onerror = () => {
      // Keep the current artwork visible if the next file is unavailable.
    };
    preload.src = source;
  }

  function updateDeckBArtwork(source) {
    if (!source || !djDeckBArt || source === djDeckBArt.getAttribute('src')) return;
    const preload = new Image();
    preload.onload = () => { djDeckBArt.src = preload.src; };
    preload.src = source;
  }

  function updateCassettePlayButton(playing) {
    if (!cassettePlayBtn) return;
    cassettePlayBtn.classList.toggle('is-pressed', playing);
    cassettePlayBtn.setAttribute('aria-pressed', String(playing));
    cassettePlayBtn.innerHTML = playing
      ? '<i class="fas fa-pause"></i>'
      : '<i class="fas fa-play"></i>';
  }

  function setStatus(message = '') {
    if (!listenStatus) return;
    listenStatus.textContent = message;
    listenStatus.hidden = !message;
  }

  function playPrimary() {
    if (!playlistItems.length) return;
    if (currentMode !== 'simple' || audioGraphContext) ensureAudioGraph();
    audioPlayer.play().catch(error => {
      if (error.name !== 'AbortError') setStatus('Unable to play this song. Try Play again or choose another track.');
    });
  }

  function loadTrack(index, autoplay = true) {
    const track = playlistItems[index];
    if (!track) return;
    currentTrack = index;
    updateDJDeckReadout('left', audioPlayer);
    audioPlayer.src = track.dataset.src || track.getAttribute('data-src');
    audioPlayer.load();
    setStatus();
    if (autoplay) playPrimary();
    songTitle.textContent = track.dataset.title || track.getAttribute('songTitle') || '';
    if (mixerSongTitle) mixerSongTitle.textContent = songTitle.textContent;
    if (channelATitle) channelATitle.textContent = songTitle.textContent;
    if (leftDeckTitle) leftDeckTitle.textContent = songTitle.textContent;
    document.querySelectorAll('.dj-deck--left .dj-track-title').forEach(title => { title.textContent = songTitle.textContent; });
    songTitle2.textContent = `${track.dataset.artist || track.getAttribute('songArtist') || ''} - ${songTitle.textContent}`;
    songAlbum.textContent = track.dataset.album || track.getAttribute('songAlbum') || '';
    songArtist.textContent = track.dataset.artist || track.getAttribute('songArtist') || '';
    if (cassetteTrackTitle) cassetteTrackTitle.textContent = songTitle.textContent;
    if (cassetteTrackMeta) cassetteTrackMeta.textContent = `${songAlbum.textContent} · ${songArtist.textContent}`;
    if (cassetteTrackCode) cassetteTrackCode.textContent = `Track ${track.dataset.track || track.textContent.trim().split(' - ')[0] || index + 1}`;
    if (ogTrackTitle) ogTrackTitle.textContent = songTitle.textContent;
    if (ogTrackMeta) ogTrackMeta.textContent = `${songAlbum.textContent} · ${songArtist.textContent}`;
    updateArtwork(track.dataset.art || track.getAttribute('songArt'));
    playlistItems.forEach(item => item.classList.toggle('active', item === track));
    const details = document.getElementById('listenDetails');
    if (details) {
      details.href = track.querySelector('.track-detail').href;
      details.hidden = false;
    }
    updateListeningState();
    updateMetadata();
  }

  function loadDJDeckBTrack(index, autoplay = false) {
    const track = playlistItems[index];
    if (!track || !djDeckBAudio) return;
    djDeckBTrack = index;
    djDeckBAudio.src = track.dataset.src || track.getAttribute('data-src');
    djDeckBAudio.load();
    updateDJDeckReadout('right', djDeckBAudio);
    if (djDeckBTitle) djDeckBTitle.textContent = track.dataset.title || track.getAttribute('songTitle') || '';
    updateDeckBArtwork(track.dataset.art || track.getAttribute('songArt'));
    if (autoplay) djDeckBAudio.play().catch(() => {});
  }

  function applyMixer() {
    const master = Number(volumeBar?.value || 1);
    if (listenVolume) listenVolume.value = String(master);
    if (cassetteVolumeBar && cassetteVolumeBar.value !== String(master)) cassetteVolumeBar.value = String(master);
    const cross = Number(djCrossfader?.value ?? crossfader?.value ?? -1);
    const aBlend = cross > 0 ? 1 - cross : 1;
    const bBlend = cross < 0 ? 1 + cross : 1;
    const mixing = currentMode === 'original' || currentMode === 'dj';
    audioPlayer.volume = mixing ? master * Number(channelALevel?.value || 0.98) * Number(channelAGain?.value || 0.7) * aBlend : master;
    if (djDeckBAudio) djDeckBAudio.volume = master * Number(channelBLevel?.value || 0.98) * Number(channelBGain?.value || 0.7) * bBlend;
    if (channelBAudio) channelBAudio.volume = 0;
    if (midiGain) midiGain.gain.value = currentMode === 'original' && !audioPlayer.muted ? master * Number(channelBLevel?.value || 0.98) * Number(channelBGain?.value || 0.7) * bBlend * 0.65 : 0;
    if (djDeckBAudio) djDeckBAudio.muted = audioPlayer.muted;
    updateMuteButton();
  }

  function ensureAudioGraph() {
    if (audioGraphContext && audioGraphContext.state !== 'closed') {
      if (audioGraphContext.state === 'suspended') audioGraphContext.resume().catch(() => {});
      return;
    }
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext || !audioPlayer) return;
    try {
      audioGraphContext = new AudioContext();
      const connect = media => {
        if (!media) return null;
        const analyser = audioGraphContext.createAnalyser();
        analyser.fftSize = 256;
        analyser.smoothingTimeConstant = 0.72;
        audioGraphContext.createMediaElementSource(media).connect(analyser).connect(audioGraphContext.destination);
        return analyser;
      };
      deckAAnalyser = connect(audioPlayer);
      deckBAnalyser = connect(djDeckBAudio);
      deckAData = deckAAnalyser ? new Uint8Array(deckAAnalyser.fftSize) : null;
      deckBData = deckBAnalyser ? new Uint8Array(deckBAnalyser.fftSize) : null;
      applyMixer();
    } catch (error) {
      // Keep playback working if a browser refuses a media graph.
      audioGraphContext = null;
      deckAAnalyser = null;
      deckBAnalyser = null;
    }
  }

  function ensureMidi() {
    if (midiContext && midiContext.state !== 'closed') return;
    midiContext = null;
    midiGain = null;
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    midiContext = new AudioContext();
    midiGain = midiContext.createGain();
    midiGain.gain.value = 0.65;
    midiGain.connect(midiContext.destination);
    applyMixer();
  }

  function updateMeters() {
    if (currentMode === 'simple' || document.hidden) return;
    const readLevel = (analyser, data, fallback) => {
      if (!analyser || !data) return fallback;
      analyser.getByteTimeDomainData(data);
      let peak = 0;
      for (const sample of data) peak = Math.max(peak, Math.abs(sample - 128));
      return Math.min(6, Math.round((peak / 128) * 9));
    };
    const audioLevel = readLevel(deckAAnalyser, deckAData, 0);
    const secondLevel = currentMode === 'dj'
      ? readLevel(deckBAnalyser, deckBData, 0)
      : Math.round(midiPulse * 6);
    mixerMeters.forEach((meter, meterIndex) => {
      const level = meterIndex === 0 ? audioLevel : secondLevel;
      [...meter.querySelectorAll('i')].forEach((bar, barIndex) => bar.classList.toggle('is-lit', barIndex < level));
    });
    midiPulse *= 0.82;
  }

  window.setInterval(updateMeters, 90);

  function wakeMidi() {
    if (currentMode !== 'original') return false;
    ensureMidi();
    if (!midiContext || !midiGain) return false;
    if (midiContext.state === 'suspended') midiContext.resume().catch(() => {});
    return true;
  }

  function playMidiNote(offset) {
    if (!wakeMidi()) return;
    midiPulse = 1;
    const oscillator = midiContext.createOscillator();
    const envelope = midiContext.createGain();
    oscillator.type = 'triangle';
    oscillator.frequency.value = 440 * Math.pow(2, ((midiOctave - 4) * 12 + offset - 9) / 12);
    envelope.gain.setValueAtTime(0.0001, midiContext.currentTime);
    envelope.gain.exponentialRampToValueAtTime(0.8, midiContext.currentTime + 0.015);
    envelope.gain.exponentialRampToValueAtTime(0.0001, midiContext.currentTime + 0.65);
    oscillator.connect(envelope).connect(midiGain);
    oscillator.start();
    oscillator.stop(midiContext.currentTime + 0.7);
  }

  function toggleDeckB() {
    if (!djDeckBAudio?.src) loadDJDeckBTrack(djDeckBTrack);
    ensureAudioGraph();
    if (djDeckBAudio?.paused) djDeckBAudio.play().catch(() => {});
    else djDeckBAudio?.pause();
  }

  function maybeAutoBlend() {
    if (currentMode !== 'dj' || !autoBlendEnabled || !djDeckBAudio || !audioPlayer.duration || !djDeckBAudio.src) return;
    const remaining = audioPlayer.duration - audioPlayer.currentTime;
    const blendControl = djCrossfader || crossfader;
    if (!autoBlendStarted && remaining <= 8) {
      autoBlendStarted = true;
      if (blendControl) blendControl.value = '-1';
      djDeckBAudio.currentTime = 0;
      djDeckBAudio.play().catch(() => {});
    }
    if (autoBlendStarted && blendControl) {
      const progress = Math.max(0, Math.min(1, (8 - remaining) / 8));
      blendControl.value = String(-1 + progress * 2);
      applyMixer();
    }
  }

  function toggleAutoBlend() {
    autoBlendEnabled = !autoBlendEnabled;
    autoBlendStarted = false;
    if (djAutoBlend) {
      djAutoBlend.setAttribute('aria-pressed', String(autoBlendEnabled));
      djAutoBlend.textContent = autoBlendEnabled ? 'AUTO ON' : 'AUTO BLEND';
    }
    const blendControl = djCrossfader || crossfader;
    if (autoBlendEnabled && blendControl) blendControl.value = '-1';
    if (!autoBlendEnabled && blendControl) blendControl.value = '0';
    applyMixer();
  }

  function startExternalMidiNote(note, velocity = 0.8) {
    if (!wakeMidi()) return;
    const previous = externalMidiNotes.get(note);
    if (previous) stopExternalMidiNote(note);
    midiPulse = 1;
    const oscillator = midiContext.createOscillator();
    const envelope = midiContext.createGain();
    oscillator.type = 'triangle';
    oscillator.frequency.value = 440 * Math.pow(2, (note - 69) / 12);
    const now = midiContext.currentTime;
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(Math.max(0.03, velocity) * 0.8, now + 0.012);
    oscillator.connect(envelope).connect(midiGain);
    oscillator.start(now);
    externalMidiNotes.set(note, { oscillator, envelope });
  }

  function stopExternalMidiNote(note) {
    const active = externalMidiNotes.get(note);
    if (!active || !midiContext) return;
    const now = midiContext.currentTime;
    active.envelope.gain.cancelScheduledValues(now);
    active.envelope.gain.setTargetAtTime(0.0001, now, 0.06);
    active.oscillator.stop(now + 0.28);
    externalMidiNotes.delete(note);
  }

  function handleMidiMessage(event) {
    if (currentMode !== 'original') return;
    const [status, note, velocity] = event.data;
    const command = status & 0xf0;
    if (command === 0x90 && velocity > 0) startExternalMidiNote(note, velocity / 127);
    else if (command === 0x80 || (command === 0x90 && velocity === 0)) stopExternalMidiNote(note);
  }

  function updateMidiDeviceStatus(text) {
    if (midiDeviceStatus) midiDeviceStatus.textContent = text;
  }

  async function connectMidiDevice() {
    if (!navigator.requestMIDIAccess) {
      updateMidiDeviceStatus('Use Chrome or Edge');
      return;
    }
    try {
      midiAccess = midiAccess || await navigator.requestMIDIAccess();
      const inputs = [...midiAccess.inputs.values()];
      inputs.forEach(input => { input.onmidimessage = handleMidiMessage; });
      midiAccess.onstatechange = () => connectMidiDevice();
      updateMidiDeviceStatus(inputs[0] ? `${inputs[0].name || 'Keyboard'} ready` : 'Plug in keyboard');
    } catch (error) {
      updateMidiDeviceStatus('MIDI permission needed');
    }
  }

  function playDrum(type) {
    if (!wakeMidi()) return;
    midiPulse = 1;
    const now = midiContext.currentTime;
    const oscillator = midiContext.createOscillator();
    const envelope = midiContext.createGain();
    const duration = type === 'hat' ? 0.08 : 0.24;
    oscillator.type = type === 'kick' ? 'sine' : type === 'snare' ? 'triangle' : 'square';
    oscillator.frequency.setValueAtTime(type === 'kick' ? 150 : type === 'snare' ? 190 : 900, now);
    if (type === 'kick') oscillator.frequency.exponentialRampToValueAtTime(55, now + duration);
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(type === 'hat' ? 0.22 : 0.55, now + 0.008);
    envelope.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    oscillator.connect(envelope).connect(midiGain);
    oscillator.start(now);
    oscillator.stop(now + duration + 0.02);
  }

  function loadChannelB(index) {
    const track = playlistItems[index];
    if (!track || !channelBAudio) return;
    channelBTrack = index;
    channelBAudio.src = track.dataset.src || track.getAttribute('data-src');
    channelBAudio.load();
    if (channelBTitle) channelBTitle.textContent = 'MIDI KEYBOARD';
    const rightDjTitle = document.querySelector('.dj-deck--right .dj-track-title');
    if (rightDjTitle) rightDjTitle.textContent = track.dataset.title || track.getAttribute('songTitle') || '';
    applyMixer();
  }

  function setMode(mode) {
    if (!['simple', 'original', 'dj', 'cassette'].includes(mode)) mode = 'simple';
    currentMode = mode;
    if (mode !== 'simple') lastStudioMode = mode;
    if (studioTools) studioTools.hidden = mode === 'simple';
    studioToggle?.setAttribute('aria-expanded', String(mode !== 'simple'));
    if (mode !== 'dj') {
      djDeckBAudio?.pause();
      if (autoBlendEnabled) toggleAutoBlend();
    } else if (!djDeckBAudio?.src) loadDJDeckBTrack(djDeckBTrack);
    if (mode !== 'original') {
      [...externalMidiNotes.keys()].forEach(stopExternalMidiNote);
      channelBAudio?.pause();
    }
    mixerChannelLabels.forEach((label, index) => { label.textContent = mode === 'dj' ? (index === 0 ? 'A DECK A' : 'B DECK B') : (index === 0 ? 'A RECORD' : 'B MIDI'); });
    if (sharedMixer && sharedMixerHome && djMixerSlot) {
      if (mode === 'dj') djMixerSlot.prepend(sharedMixer);
      else sharedMixerHome.append(sharedMixer);
    }
    document.querySelectorAll('[data-player-visual]').forEach(visual => {
      const active = visual.dataset.playerVisual === mode;
      visual.classList.toggle('is-hidden', !active);
      visual.setAttribute('aria-hidden', String(!active));
    });
    document.querySelectorAll('[data-player-mode]').forEach(button => {
      button.classList.toggle('is-active', button.dataset.playerMode === mode);
      button.setAttribute('aria-pressed', String(button.dataset.playerMode === mode));
    });
    // Every visit starts in listening mode; tools never change the current source or position.
    if (mode !== 'simple' && !audioPlayer.paused) ensureAudioGraph();
    applyMixer();
    updateMotion();
  }

  window.searchAlbum = albumTitle => {
    searchInput.value = albumTitle;
    searchInput.dispatchEvent(new Event('input'));
  };

  function toggleAudio() {
    if (audioPlayer.paused) {
      playPrimary();
    } else {
      audioPlayer.pause();
    }
  }

  function updateListeningState() {
    const playing = !audioPlayer.paused;
    if (listenPlay) {
      listenPlay.innerHTML = `<i class="fas fa-${playing ? 'pause' : 'play'}" aria-hidden="true"></i>`;
      listenPlay.setAttribute('aria-label', playing ? 'Pause' : 'Play');
      listenPlay.title = playing ? 'Pause' : 'Play';
    }
    playlistItems.forEach((item, index) => {
      const selected = index === currentTrack;
      item.classList.toggle('active', selected);
      item.querySelector('.track-main')?.setAttribute('aria-label', `${selected && playing ? 'Pause' : 'Play'} ${item.getAttribute('songTitle')}`);
      if (selected) item.setAttribute('aria-current', 'true');
      else item.removeAttribute('aria-current');
      const icon = item.querySelector('.track-play i');
      if (icon) icon.className = `fas fa-${selected && playing ? 'pause' : 'play'}`;
    });
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = playing ? 'playing' : 'paused';
  }

  function updateMuteButton() {
    const muted = audioPlayer.muted || Number(volumeBar?.value) === 0;
    if (!listenMute) return;
    listenMute.innerHTML = `<i class="fas fa-volume-${muted ? 'mute' : 'up'}" aria-hidden="true"></i>`;
    listenMute.setAttribute('aria-pressed', String(muted));
    listenMute.setAttribute('aria-label', muted ? 'Unmute' : 'Mute');
    listenMute.title = muted ? 'Unmute' : 'Mute';
  }

  studioToggle?.addEventListener('click', () => setMode(currentMode === 'simple' ? lastStudioMode : 'simple'));
  listenPlay?.addEventListener('click', toggleAudio);
  document.getElementById('listenPrev')?.addEventListener('click', () => prevBtn?.click());
  document.getElementById('listenNext')?.addEventListener('click', () => nextBtn?.click());
  listenMute?.addEventListener('click', () => {
    const muted = audioPlayer.muted || Number(volumeBar?.value) === 0;
    audioPlayer.muted = !muted;
    if (muted && Number(volumeBar?.value) === 0) volumeBar.value = '0.7';
    applyMixer();
  });
  listenVolume?.addEventListener('input', () => {
    if (volumeBar) volumeBar.value = listenVolume.value;
    audioPlayer.muted = false;
    applyMixer();
  });
  listenSeek?.addEventListener('input', () => {
    if (Number.isFinite(audioPlayer.duration)) audioPlayer.currentTime = Math.min(Number(listenSeek.value), audioPlayer.duration);
  });
  audioPlayer.addEventListener('play', updateListeningState);
  audioPlayer.addEventListener('pause', updateListeningState);
  audioPlayer.addEventListener('loadstart', () => { if (!audioPlayer.paused) setStatus('Loading song...'); });
  audioPlayer.addEventListener('waiting', () => setStatus('Buffering...'));
  audioPlayer.addEventListener('playing', () => setStatus());
  audioPlayer.addEventListener('canplay', () => setStatus());
  audioPlayer.addEventListener('error', () => setStatus('This audio file is unavailable. Choose another track or try again.'));
  audioPlayer.addEventListener('volumechange', updateMuteButton);

  playPauseBtn?.addEventListener('click', toggleAudio);
  djPlayButtons.forEach(button => button.addEventListener('click', () => button.dataset.deck === 'b' ? toggleDeckB() : toggleAudio()));
  let lastTurntablePointer = 0;
  startStopBtn?.addEventListener('click', () => {
    if (Date.now() - lastTurntablePointer > 500) toggleAudio();
  });
  startStopBtn?.addEventListener('pointerup', event => {
    event.preventDefault();
    lastTurntablePointer = Date.now();
    toggleAudio();
  });
  cassettePlayBtn?.addEventListener('click', () => playPauseBtn?.click());
  cassettePrevBtn?.addEventListener('click', () => prevBtn?.click());
  cassetteStopBtn?.addEventListener('click', () => {
    audioPlayer.pause();
    audioPlayer.currentTime = 0;
  });
  cassetteNextBtn?.addEventListener('click', () => nextBtn?.click());
  prevBtn?.addEventListener('click', () => loadTrack((currentTrack - 1 + playlistItems.length) % playlistItems.length));
  nextBtn?.addEventListener('click', () => loadTrack((currentTrack + 1) % playlistItems.length));
  djPrevButtons.forEach(button => button.addEventListener('click', () => button.dataset.deck === 'b' ? loadDJDeckBTrack((djDeckBTrack - 1 + playlistItems.length) % playlistItems.length) : loadTrack((currentTrack - 1 + playlistItems.length) % playlistItems.length)));
  djNextButtons.forEach(button => button.addEventListener('click', () => button.dataset.deck === 'b' ? loadDJDeckBTrack((djDeckBTrack + 1) % playlistItems.length) : loadTrack((currentTrack + 1) % playlistItems.length)));
  djCueNext?.addEventListener('click', () => loadDJDeckBTrack((currentTrack + 1) % playlistItems.length));
  djAutoBlend?.addEventListener('click', toggleAutoBlend);
  audioPlayer.addEventListener('ended', () => loadTrack((currentTrack + 1) % playlistItems.length));
  channelBPlayBtn?.addEventListener('click', () => {
    if (channelBAudio?.paused) channelBAudio.play().catch(() => {});
    else channelBAudio?.pause();
  });
  channelBPrevBtn?.addEventListener('click', () => loadChannelB((channelBTrack - 1 + playlistItems.length) % playlistItems.length));
  channelBNextBtn?.addEventListener('click', () => loadChannelB((channelBTrack + 1) % playlistItems.length));
  channelAStopBtn?.addEventListener('click', () => { audioPlayer.pause(); audioPlayer.currentTime = 0; });
  channelBStopBtn?.addEventListener('click', () => { if (channelBAudio) { channelBAudio.pause(); channelBAudio.currentTime = 0; } });
  audioPlayer.addEventListener('play', () => { if (currentMode !== 'simple' || audioGraphContext) ensureAudioGraph(); if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-pause"></i>'; djPlayButtons.filter(button => button.dataset.deck !== 'b').forEach(button => { button.innerHTML = '<i class="fas fa-pause"></i>'; }); if (startStopBtn) startStopBtn.innerHTML = '<i class="fas fa-stop"></i>'; updateCassettePlayButton(true); cancelAnimationFrame(animationFrameId); updateMotion(); });
  audioPlayer.addEventListener('pause', () => { if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-play"></i>'; djPlayButtons.filter(button => button.dataset.deck !== 'b').forEach(button => { button.innerHTML = '<i class="fas fa-play"></i>'; }); if (startStopBtn) startStopBtn.innerHTML = '<i class="fas fa-play"></i>'; updateCassettePlayButton(false); cassetteVisual?.classList.remove('is-playing'); leftDeck?.classList.remove('is-playing'); originalArt?.classList.remove('is-playing'); updateMotion(); cancelAnimationFrame(animationFrameId); });
  djDeckBAudio?.addEventListener('play', () => { ensureAudioGraph(); djPlayButtons.filter(button => button.dataset.deck === 'b').forEach(button => { button.innerHTML = '<i class="fas fa-pause"></i>'; }); updateMotion(); });
  djDeckBAudio?.addEventListener('pause', () => { djPlayButtons.filter(button => button.dataset.deck === 'b').forEach(button => { button.innerHTML = '<i class="fas fa-play"></i>'; }); updateMotion(); });
  channelBAudio?.addEventListener('play', () => { if (channelBPlayBtn) channelBPlayBtn.innerHTML = '<i class="fas fa-pause"></i>'; });
  channelBAudio?.addEventListener('pause', () => { if (channelBPlayBtn) channelBPlayBtn.innerHTML = '<i class="fas fa-play"></i>'; });
  updateCassettePlayButton(false);
  const updatePlaylistPage = (items = filteredItems) => {
    const pageCount = Math.max(1, Math.ceil(items.length / playlistPageSize));
    playlistPage = Math.min(Math.max(playlistPage, 0), pageCount - 1);
    playlistItems.forEach(item => { item.style.display = 'none'; });
    items.slice(playlistPage * playlistPageSize, (playlistPage + 1) * playlistPageSize)
      .forEach(item => { item.style.display = ''; });
    if (playlistPageStatus) playlistPageStatus.textContent = items.length
      ? `Tracks ${playlistPage * playlistPageSize + 1}-${Math.min((playlistPage + 1) * playlistPageSize, items.length)} of ${items.length}`
      : 'No matching tracks';
    if (playlistPrev) playlistPrev.disabled = playlistPage === 0;
    if (playlistNext) playlistNext.disabled = playlistPage >= pageCount - 1;
    const empty = document.getElementById('playlistEmpty');
    if (empty) { empty.hidden = items.length > 0; empty.textContent = playlistItems.length ? 'No matching tracks.' : 'No tracks available yet.'; }
    playlist.scrollTop = 0;
  };
  playlistPrev?.addEventListener('click', () => { playlistPage -= 1; updatePlaylistPage(); playlist.scrollIntoView({ block: 'start', behavior: 'smooth' }); });
  playlistNext?.addEventListener('click', () => { playlistPage += 1; updatePlaylistPage(); playlist.scrollIntoView({ block: 'start', behavior: 'smooth' }); });
  playlist.addEventListener('click', event => {
    if (event.target.closest('a')) return;
    const track = event.target.closest('li[data-src]');
    const index = playlistItems.indexOf(track);
    if (index >= 0) {
      if (currentMode === 'dj' && (event.shiftKey || event.altKey)) loadDJDeckBTrack(index);
      else if (index === currentTrack) toggleAudio();
      else loadTrack(index);
    }
  });
  searchInput?.addEventListener('input', () => {
    const query = searchInput.value.trim().toLowerCase();
    filteredItems = playlistItems.filter(item => {
      const text = `${item.dataset.title || item.getAttribute('songTitle') || ''} ${item.dataset.artist || item.getAttribute('songArtist') || ''} ${item.dataset.album || item.getAttribute('songAlbum') || ''}`.toLowerCase();
      return text.includes(query);
    });
    playlistPage = 0;
    updatePlaylistPage();
    const clear = document.getElementById('clearSearch');
    if (clear) clear.hidden = !query;
    document.querySelectorAll('[data-album-filter]').forEach(button => button.setAttribute('aria-pressed', String(query === button.dataset.albumFilter.toLowerCase())));
  });
  document.getElementById('clearSearch')?.addEventListener('click', () => { window.searchAlbum(''); searchInput.focus(); });
  document.querySelectorAll('[data-album-filter]').forEach(button => button.addEventListener('click', () => {
    window.searchAlbum(button.dataset.albumFilter);
    searchInput.focus({ preventScroll: true });
    searchInput.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }));
  updatePlaylistPage();
  const syncPrimaryTiming = () => {
    const total = Number.isFinite(audioPlayer.duration) ? audioPlayer.duration : 0;
    if (duration) duration.textContent = formatTime(total);
    if (seekBar) seekBar.max = total;
    const listenDuration = document.getElementById('listenDuration');
    if (listenDuration) listenDuration.textContent = formatTime(total);
    if (listenSeek) { listenSeek.max = total; listenSeek.disabled = total <= 0; }
    updateDJDeckReadout('left', audioPlayer);
  };
  audioPlayer.addEventListener('loadedmetadata', syncPrimaryTiming);
  audioPlayer.addEventListener('durationchange', syncPrimaryTiming);
  audioPlayer.addEventListener('emptied', () => { syncPrimaryTiming(); syncListeningTime(); });
  function syncListeningTime() {
    const elapsed = Number.isFinite(audioPlayer.currentTime) ? audioPlayer.currentTime : 0;
    const label = document.getElementById('listenElapsed');
    if (label) label.textContent = formatTime(elapsed);
    if (listenSeek) {
      listenSeek.value = elapsed;
      listenSeek.setAttribute('aria-valuetext', `${formatTime(elapsed)} of ${formatTime(Number.isFinite(audioPlayer.duration) ? audioPlayer.duration : 0)}`);
    }
  }
  audioPlayer.addEventListener('timeupdate', () => {
    syncListeningTime();
    if (currentTime) currentTime.textContent = formatTime(audioPlayer.currentTime);
    if (seekBar) seekBar.value = audioPlayer.currentTime;
    updateDJDeckReadout('left', audioPlayer);
    maybeAutoBlend();
    const progress = audioPlayer.duration ? audioPlayer.currentTime / audioPlayer.duration : 0;
    if (cassetteShell) {
      cassetteShell.style.setProperty('--tape-progress', progress.toFixed(4));
      cassetteShell.style.setProperty('--tape-position', `${(progress * 100).toFixed(2)}%`);
      // The left reel starts full and transfers its tape mass to the right reel.
      cassetteShell.style.setProperty('--left-core', (1 - progress * 0.7).toFixed(3));
      cassetteShell.style.setProperty('--right-core', (0.3 + progress * 0.7).toFixed(3));
    }
  });
  const syncSecondaryTiming = () => updateDJDeckReadout('right', djDeckBAudio);
  djDeckBAudio?.addEventListener('loadedmetadata', syncSecondaryTiming);
  djDeckBAudio?.addEventListener('durationchange', syncSecondaryTiming);
  djDeckBAudio?.addEventListener('emptied', syncSecondaryTiming);
  djDeckBAudio?.addEventListener('timeupdate', syncSecondaryTiming);
  djDeckBAudio?.addEventListener('ended', () => { if (autoBlendEnabled) { autoBlendStarted = false; loadDJDeckBTrack((djDeckBTrack + 1) % playlistItems.length, true); } });
  seekBar?.addEventListener('input', () => { audioPlayer.currentTime = seekBar.value; });
  djSeekBars.forEach(bar => bar.addEventListener('input', () => { if (bar.dataset.deck === 'b' && djDeckBAudio) djDeckBAudio.currentTime = bar.value; else audioPlayer.currentTime = bar.value; }));
  const setVolume = () => { applyMixer(); };
  const setCassetteVolume = () => { if (volumeBar && cassetteVolumeBar) volumeBar.value = cassetteVolumeBar.value; applyMixer(); };
  volumeBar?.addEventListener('input', setVolume);
  volumeBar?.addEventListener('change', setVolume);
  cassetteVolumeBar?.addEventListener('input', setCassetteVolume);
  cassetteVolumeBar?.addEventListener('change', setCassetteVolume);
  if (volumeBar) audioPlayer.volume = Number(volumeBar.value);
  [channelALevel, channelBLevel, crossfader].forEach(control => control?.addEventListener('input', applyMixer));
  [channelAGain, channelBGain].forEach(control => control?.addEventListener('input', applyMixer));
  djCrossfader?.addEventListener('input', () => { if (crossfader) crossfader.value = djCrossfader.value; applyMixer(); });
  midiOctaveDown?.addEventListener('click', () => { midiOctave = Math.max(1, midiOctave - 1); if (midiOctaveValue) midiOctaveValue.textContent = `OCT ${midiOctave}`; });
  midiOctaveUp?.addEventListener('click', () => { midiOctave = Math.min(7, midiOctave + 1); if (midiOctaveValue) midiOctaveValue.textContent = `OCT ${midiOctave}`; });
  midiDeviceConnect?.addEventListener('click', connectMidiDevice);
  midiPads.forEach(pad => pad.addEventListener('pointerdown', event => { event.preventDefault(); pad.classList.add('is-hit'); playDrum(pad.dataset.drum); window.setTimeout(() => pad.classList.remove('is-hit'), 100); }));
  const midiKeys = [...document.querySelectorAll('[data-midi-note]')];
  midiKeys.forEach(key => {
    const trigger = event => { event.preventDefault(); playMidiNote(Number(key.dataset.midiNote)); };
    if (window.PointerEvent) key.addEventListener('pointerdown', trigger);
    else key.addEventListener('touchstart', trigger, { passive: false });
  });
  document.querySelectorAll('[data-player-mode]').forEach(button => button.addEventListener('click', () => setMode(button.dataset.playerMode)));
  setMode(listenPlay ? 'simple' : 'original');
  if (playlistItems.length && listenPlay) loadTrack(0, false);
  if (!playlistItems.length) {
    [listenPlay, studioToggle, listenMute, listenVolume, document.getElementById('listenPrev'), document.getElementById('listenNext')].forEach(button => { if (button) button.disabled = true; });
    songTitle.textContent = 'No tracks available';
  }
  if ('mediaSession' in navigator) {
    const handlers = { play: playPrimary, pause: () => audioPlayer.pause(), previoustrack: () => prevBtn?.click(), nexttrack: () => nextBtn?.click(), seekto: details => { if (Number.isFinite(audioPlayer.duration)) audioPlayer.currentTime = Math.min(details.seekTime, audioPlayer.duration); } };
    Object.entries(handlers).forEach(([action, handler]) => { try { navigator.mediaSession.setActionHandler(action, handler); } catch (_) { /* Some browsers support fewer media actions. */ } });
  }
  syncPrimaryTiming();
  syncSecondaryTiming();
  applyMixer();
  updateMetadata();
}
