document.addEventListener('DOMContentLoaded', () => {
    const canvas = document.getElementById('songWaveform');
    const source = document.getElementById('songWaveformData');
    if (!canvas || !source) return;
    let samples;
    try {
        samples = JSON.parse(source.textContent);
    } catch {
        return;
    }
    if (!Array.isArray(samples) || !samples.length || !samples.every(Number.isFinite)) return;
    const context = canvas.getContext('2d');
    if (!context) return;
    const audio = document.getElementById('audioPlayer');
    const draw = () => {
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;
        if (!width || !height) return;
        const ratio = window.devicePixelRatio || 1;
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        context.setTransform(ratio, 0, 0, ratio, 0, 0);
        context.fillStyle = getComputedStyle(canvas.parentElement).color;
        const count = Math.min(samples.length, Math.max(1, Math.floor(width / 4)));
        const step = width / count;
        for (let i = 0; i < count; i += 1) {
            const start = Math.floor(i * samples.length / count);
            const end = Math.floor((i + 1) * samples.length / count);
            let peak = 0;
            for (let j = start; j < end; j += 1) peak = Math.max(peak, samples[j]);
            const bar = Math.max(1, Math.min(1, peak) * (height - 12));
            context.fillRect(i * step, (height - bar) / 2, Math.max(1, step - 2), bar);
        }
        if (audio && Number.isFinite(audio.duration) && audio.duration > 0) {
            const progress = Math.max(0, Math.min(1, audio.currentTime / audio.duration));
            context.fillStyle = '#fff1cf';
            context.fillRect(Math.min(width - 2, width * progress), 4, 2, height - 8);
        }
    };
    if (window.ResizeObserver) new ResizeObserver(draw).observe(canvas);
    else window.addEventListener('resize', draw);
    if (audio) {
        audio.addEventListener('timeupdate', draw);
        audio.addEventListener('loadedmetadata', draw);
    }
    draw();
});
