const audioPlayer = document.getElementById('audioPlayer');
const playPauseBtn = document.getElementById('playPauseBtn');
const prevBtn = document.getElementById('prevBtn');
const nextBtn = document.getElementById('nextBtn');
const playlist = document.getElementById('playlist');
const seekBar = document.getElementById('seekBar');
const volumeBar = document.getElementById('volumeBar');
const currentTime = document.getElementById('currentTime');
const duration = document.getElementById('duration');
const songTitle = document.getElementById('songTitle');
const songTitle2 = document.getElementById('songTitle2');
const cassette = document.getElementById('albumCassette');
const cassetteShell = cassette?.querySelector('.cassette-shell');
const cassetteTitle = cassette?.querySelector('.cassette-track-title');

if (audioPlayer && playlist) {
  const playlistItems = [...playlist.querySelectorAll('.song-list')];
  let currentTrack = 0;

  const audioItem = row => row?.querySelector('li[data-src]');
  const playableIndexes = () => playlistItems
    .map((item, index) => audioItem(item)?.dataset.src ? index : -1)
    .filter(index => index >= 0);

  function updateSelectedTrack(track) {
    playlistItems.forEach(item => {
      const selected = item === track;
      item.classList.toggle('is-current', selected);
      item.setAttribute('aria-current', selected ? 'true' : 'false');
    });
  }

  function loadTrack(index, shouldPlay = true) {
    const playable = playableIndexes();
    if (!playable.length) return;

    const requested = Number.isInteger(index) ? index : playable[0];
    const trackIndex = playable.includes(requested)
      ? requested
      : playable.find(item => item > requested) ?? playable[0];
    const track = playlistItems[trackIndex];
    if (!track) return;

    currentTrack = trackIndex;
    const source = audioItem(track);
    if (!source?.dataset.src) return;
    audioPlayer.src = source.dataset.src;
    audioPlayer.load();
    updateSelectedTrack(track);

    if (songTitle) songTitle.textContent = source.dataset.title || '';
    if (cassetteTitle) cassetteTitle.textContent = source.dataset.title || '';
    if (songTitle2) {
      songTitle2.textContent = `${source.dataset.artist || ''} - ${source.dataset.title || ''}`;
    }

    if (shouldPlay) {
      audioPlayer.play().then(() => {
        if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-pause"></i>';
      }).catch(() => {
        if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-play"></i>';
      });
    }
  }

  function playPause() {
    if (audioPlayer.paused) {
      audioPlayer.play().catch(() => {
        if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-play"></i>';
      });
    } else {
      audioPlayer.pause();
      if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-play"></i>';
    }
  }

  function updateCassetteMotion() {
    const playing = !audioPlayer.paused;
    cassette?.classList.toggle('is-playing', playing);
  }

  function nextTrack() {
    const playable = playableIndexes();
    if (!playable.length) return;
    const position = playable.indexOf(currentTrack);
    loadTrack(playable[(position + 1) % playable.length]);
  }

  function prevTrack() {
    const playable = playableIndexes();
    if (!playable.length) return;
    const position = playable.indexOf(currentTrack);
    loadTrack(playable[(position - 1 + playable.length) % playable.length]);
  }

  function formatTime(seconds) {
    const minutes = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${minutes}:${secs < 10 ? '0' : ''}${secs}`;
  }

  playPauseBtn?.addEventListener('click', playPause);
  nextBtn?.addEventListener('click', nextTrack);
  prevBtn?.addEventListener('click', prevTrack);
  audioPlayer.addEventListener('ended', nextTrack);
  audioPlayer.addEventListener('play', updateCassetteMotion);
  audioPlayer.addEventListener('pause', updateCassetteMotion);
  audioPlayer.addEventListener('ended', () => {
    if (playPauseBtn) playPauseBtn.innerHTML = '<i class="fas fa-play"></i>';
  });

  // The whole song row is Play now; the Details link keeps navigation separate.
  playlist.addEventListener('click', event => {
    if (event.target.closest('.song-list-detail, a')) return;
    const row = event.target.closest('.song-list');
    if (!row) return;
    const index = playlistItems.indexOf(row);
    if (index >= 0) loadTrack(index);
  });

  playlist.addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    if (event.target.closest('.song-list-detail, a')) return;
    const row = event.target.closest('.song-list');
    if (!row) return;
    event.preventDefault();
    const index = playlistItems.indexOf(row);
    if (index >= 0) loadTrack(index);
  });

  audioPlayer.addEventListener('loadedmetadata', () => {
    if (duration) duration.textContent = formatTime(audioPlayer.duration);
    if (seekBar) seekBar.max = audioPlayer.duration;
  });

  audioPlayer.addEventListener('timeupdate', () => {
    if (currentTime) currentTime.textContent = formatTime(audioPlayer.currentTime);
    if (seekBar) seekBar.value = audioPlayer.currentTime;
    if (cassetteShell) {
      const progress = audioPlayer.duration ? audioPlayer.currentTime / audioPlayer.duration : 0;
      cassetteShell.style.setProperty('--tape-progress', progress.toFixed(4));
      cassetteShell.style.setProperty('--left-core', (1 - progress * 0.7).toFixed(3));
      cassetteShell.style.setProperty('--right-core', (0.3 + progress * 0.7).toFixed(3));
    }
  });

  seekBar?.addEventListener('input', () => {
    audioPlayer.currentTime = seekBar.value;
  });

  volumeBar?.addEventListener('input', () => {
    audioPlayer.volume = volumeBar.value;
  });

  const firstPlayable = playableIndexes()[0];
  if (firstPlayable !== undefined) {
    currentTrack = firstPlayable;
    updateSelectedTrack(playlistItems[firstPlayable]);
  }
}
