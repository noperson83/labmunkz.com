(() => {
    'use strict';
    const root = document.querySelector('.lab-profile');
    if (!root) return;
    const csrf = () => decodeURIComponent(document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=').slice(1).join('=') || '');
    root.querySelectorAll('[data-like-url]').forEach(button => {
        button.addEventListener('click', async () => {
            const status = button.parentElement.querySelector('.lp-action-status');
            button.disabled = true;
            status.textContent = '';
            try {
                const response = await fetch(button.dataset.likeUrl, {method: 'POST', credentials: 'same-origin', headers: {'X-CSRFToken': csrf(), 'Accept': 'application/json'}});
                if (!response.ok) throw new Error('Could not save your like. Please try again.');
                const data = await response.json();
                button.setAttribute('aria-pressed', String(data.liked));
                button.querySelector('[data-like-count]').textContent = data.likes;
            } catch (error) { status.textContent = error.message; }
            finally { button.disabled = false; }
        });
    });
    root.querySelectorAll('[data-share]').forEach(link => {
        link.addEventListener('click', async event => {
            if (!navigator.share && !navigator.clipboard) return;
            event.preventDefault();
            const status = link.parentElement.querySelector('.lp-action-status');
            try {
                if (navigator.share) await navigator.share({title: 'Lab Munkz', url: link.href});
                else { await navigator.clipboard.writeText(link.href); status.textContent = 'Post link copied.'; }
            } catch (error) {
                if (error.name !== 'AbortError') status.textContent = 'Share this link: ' + link.href;
            }
        });
    });
    root.querySelectorAll('[data-remove-post]').forEach(form => form.addEventListener('submit', event => {
        if (!window.confirm('Remove this post from the public feed? The original files will be kept.')) event.preventDefault();
    }));

    const form = root.querySelector('#composer');
    if (form) {
        const text = form.querySelector('#post-text');
        const count = form.querySelector('#lp-character-count');
        const input = form.querySelector('#post-images');
        const previews = form.querySelector('#lp-previews');
        const status = form.querySelector('#lp-upload-status');
        let previewUrls = [];
        const countText = () => { count.textContent = text.value.length + ' / 2000'; };
        text.addEventListener('input', countText);
        countText();
        const renderFiles = () => {
            previewUrls.forEach(url => URL.revokeObjectURL(url));
            previewUrls = [];
            previews.replaceChildren();
            const files = Array.from(input.files);
            let error = '';
            if (files.length > 4) error = 'Choose up to 4 photos.';
            else if (files.some(file => file.size > 10 * 1024 * 1024)) error = 'Each photo must be 10 MB or less.';
            else if (files.reduce((total, file) => total + file.size, 0) > 20 * 1024 * 1024) error = 'Photos must total 20 MB or less.';
            input.setCustomValidity(error);
            status.textContent = error;
            files.slice(0, 4).forEach((file, index) => {
                const item = document.createElement('div');
                item.className = 'lp-preview';
                const image = document.createElement('img');
                const url = URL.createObjectURL(file);
                previewUrls.push(url);
                image.src = url;
                image.alt = file.name;
                item.append(image);
                if (typeof DataTransfer !== 'undefined') {
                    const remove = document.createElement('button');
                    remove.type = 'button';
                    remove.setAttribute('aria-label', 'Remove ' + file.name);
                    remove.title = 'Remove photo';
                    const icon = document.createElement('i');
                    icon.className = 'fas fa-times';
                    icon.setAttribute('aria-hidden', 'true');
                    remove.append(icon);
                    remove.addEventListener('click', () => {
                        const next = new DataTransfer();
                        files.forEach((f, i) => { if (i !== index) next.items.add(f); });
                        input.files = next.files;
                        renderFiles();
                    });
                    item.append(remove);
                }
                previews.append(item);
            });
        };
        input.addEventListener('change', renderFiles);
        form.addEventListener('submit', () => {
            const button = form.querySelector('button[type="submit"]');
            button.disabled = true;
            status.textContent = 'Publishing...';
        });
        window.addEventListener('pageshow', () => {
            form.querySelector('button[type="submit"]').disabled = false;
            countText();
            renderFiles();
        });
    }

    const player = root.querySelector('#lp-player');
    const tracks = Array.from(root.querySelectorAll('[data-track-src]'));
    if (player && tracks.length) {
        let current = 0;
        const playTrack = async index => {
            current = index;
            tracks.forEach((track, i) => {
                if (i === index) track.setAttribute('aria-current', 'true');
                else track.removeAttribute('aria-current');
            });
            root.querySelector('#lp-track-title').textContent = tracks[index].dataset.trackTitle;
            player.src = tracks[index].dataset.trackSrc;
            try { await player.play(); }
            catch { root.querySelector('#lp-track-title').textContent = tracks[index].dataset.trackTitle + ' - press play to retry'; }
        };
        tracks.forEach((track, index) => track.addEventListener('click', () => playTrack(index)));
        player.addEventListener('ended', () => { if (current + 1 < tracks.length) playTrack(current + 1); });
    }
})();
