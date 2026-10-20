document.addEventListener('DOMContentLoaded', () => {
  const toggle = document.getElementById('stemToggle');
  const player = document.getElementById('stemPlayer');
  if (!toggle || !player) return;

  const master = document.getElementById('stemMasterPlay');
  const seek = document.getElementById('stemSeek');
  const currentTime = document.getElementById('stemCurrentTime');
  const duration = document.getElementById('stemDuration');
  const channels = [...player.querySelectorAll('[data-stem-channel]')];
  const audios = channels.map(channel => channel.querySelector('audio')).filter(Boolean);
  let isPlaying = false;

  const format = seconds => {
    const whole = Math.max(0, Math.floor(Number(seconds) || 0));
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
  };

  function setButton() {
    if (master) master.innerHTML = `<i class="fas fa-${isPlaying ? 'pause' : 'play'}"></i>`;
  }

  function syncPosition(value) {
    audios.forEach(audio => {
      if (Math.abs(audio.currentTime - value) > .08) audio.currentTime = value;
    });
    if (seek) seek.value = value;
    if (currentTime) currentTime.textContent = format(value);
  }

  async function playAll() {
    if (!audios.length) return;
    const results = await Promise.allSettled(audios.map(audio => audio.play()));
    isPlaying = results.some(result => result.status === 'fulfilled');
    setButton();
  }

  function pauseAll() {
    audios.forEach(audio => audio.pause());
    isPlaying = false;
    setButton();
  }

  toggle.addEventListener('click', () => {
    const open = player.hidden;
    player.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    if (open && audios[0]) audios[0].load();
  });
  master?.addEventListener('click', () => (isPlaying ? pauseAll() : playAll()));
  seek?.addEventListener('input', () => syncPosition(Number(seek.value)));

  audios.forEach(audio => {
    audio.addEventListener('loadedmetadata', () => {
      const max = Math.max(...audios.map(item => item.duration || 0));
      if (seek) seek.max = max || 0;
      if (duration) duration.textContent = format(max);
    });
    audio.addEventListener('timeupdate', () => {
      if (audio === audios[0]) syncPosition(audio.currentTime);
    });
    audio.addEventListener('ended', () => {
      if (audio === audios[0]) pauseAll();
    });
  });

  channels.forEach(channel => {
    const audio = channel.querySelector('audio');
    const volume = channel.querySelector('[data-stem-volume]');
    const mute = channel.querySelector('[data-stem-mute]');
    const solo = channel.querySelector('[data-stem-solo]');
    volume?.addEventListener('input', () => { audio.volume = Number(volume.value); });
    mute?.addEventListener('click', () => {
      audio.muted = !audio.muted;
      mute.setAttribute('aria-pressed', String(audio.muted));
      mute.classList.toggle('is-active', audio.muted);
    });
    solo?.addEventListener('click', () => {
      const active = solo.getAttribute('aria-pressed') !== 'true';
      channels.forEach(other => {
        const otherAudio = other.querySelector('audio');
        const otherSolo = other.querySelector('[data-stem-solo]');
        otherAudio.muted = active && other !== channel;
        otherSolo?.setAttribute('aria-pressed', String(active && other === channel));
      });
      solo.classList.toggle('is-active', active);
    });
  });
  setButton();
});
