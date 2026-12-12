(() => {
    const byId = id => document.getElementById('group-hero-' + id);
    const select = byId('track'), audio = byId('audio'), status = byId('player-status');
    const actions = byId('actions'), play = byId('play'), next = byId('next'), shuffle = byId('shuffle');
    const seek = byId('seek'), time = byId('time'), duration = byId('duration');
    if (!select || !audio || !status || !actions || !play || !next || !shuffle || !seek || !time || !duration) return;
    let bag = [];
    const fmt = seconds => Number.isFinite(seconds) ? Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0') : '0:00';
    const sync = () => {
        const valid = Number.isFinite(audio.duration) && audio.duration > 0;
        seek.disabled = !valid;
        seek.max = valid ? audio.duration : 0;
        seek.value = valid ? audio.currentTime : 0;
        time.textContent = fmt(audio.currentTime);
        duration.textContent = fmt(audio.duration);
        play.textContent = audio.paused ? 'Play' : 'Pause';
    };
    const start = () => audio.play().catch(error => {
        if (error.name !== 'AbortError') status.hidden = false;
    });
    const load = resume => {
        audio.pause();
        status.hidden = true;
        audio.src = select.value;
        audio.load();
        sync();
        if (resume) start();
    };
    const advance = () => {
        const current = select.selectedIndex;
        if (shuffle.getAttribute('aria-pressed') === 'true' && select.length > 1) {
            if (!bag.length) {
                bag = Array.from({length: select.length}, (_, i) => i).filter(i => i !== current);
                for (let i = bag.length - 1; i > 0; i--) {
                    const j = Math.floor(Math.random() * (i + 1));
                    [bag[i], bag[j]] = [bag[j], bag[i]];
                }
            }
            select.selectedIndex = bag.pop();
        } else select.selectedIndex = (current + 1) % select.length;
        load(true);
    };
    select.addEventListener('change', () => { bag = []; load(!audio.paused); });
    play.addEventListener('click', () => { if (audio.paused) start(); else audio.pause(); });
    next.addEventListener('click', advance);
    shuffle.addEventListener('click', () => {
        shuffle.setAttribute('aria-pressed', String(shuffle.getAttribute('aria-pressed') !== 'true'));
        bag = [];
    });
    seek.addEventListener('input', () => { if (!seek.disabled) audio.currentTime = Number(seek.value); });
    for (const event of ['play','pause','loadedmetadata','durationchange','timeupdate','emptied']) audio.addEventListener(event, sync);
    audio.addEventListener('ended', advance);
    audio.addEventListener('error', () => { status.hidden = false; sync(); });
    audio.controls = false;
    audio.hidden = true;
    actions.hidden = false;
    sync();
})();
