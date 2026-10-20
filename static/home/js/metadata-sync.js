document.addEventListener('DOMContentLoaded', () => {
  const panel = document.querySelector('[data-metadata-sync]');
  if (!panel) return;

  const endpoint = panel.dataset.endpoint;
  const bpmEndpoint = panel.dataset.bpmEndpoint;
  const dialog = document.getElementById('metadataConfirm');
  const previewBox = document.getElementById('metadataPreview');
  const confirmTitle = document.getElementById('metadataConfirmTitle');
  const confirmMessage = document.getElementById('metadataConfirmMessage');
  const confirmButton = document.getElementById('metadataConfirmButton');
  const status = document.getElementById('metadataSyncStatus');
  let pendingOperation = '';

  const csrfToken = () => document.cookie.split('; ')
    .find(row => row.startsWith('csrftoken='))?.split('=')[1]
    || document.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';

  const labels = {
    title: 'Title', artist: 'Artist', album: 'Album', genre: 'Genre', year: 'Year',
    track_number: 'Track number', disc_number: 'Disc number', album_artist: 'Album artist',
    composer: 'Composer', publisher: 'Publisher', original_artist: 'Original artist',
    encoded_by: 'Encoded by', comment: 'Comment', lyrics: 'Lyrics'
  };

  const escapeHtml = value => String(value || '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');

  function renderPreview(rows) {
    const changed = rows.filter(row => row.different);
    previewBox.innerHTML = changed.length
      ? `<table><thead><tr><th>Field</th><th>Database</th><th>MP3</th></tr></thead><tbody>${changed.map(row => `<tr><th>${escapeHtml(labels[row.field] || row.field)}</th><td>${escapeHtml(row.database) || '<em>blank</em>'}</td><td>${escapeHtml(row.mp3) || '<em>blank</em>'}</td></tr>`).join('')}</tbody></table>`
      : '<p class="metadata-empty">The text metadata already matches.</p>';
    return changed.length;
  }

  async function request(operation) {
    const body = new URLSearchParams({ operation });
    const target = operation === 'analyze_bpm' ? bpmEndpoint : endpoint;
    const response = await fetch(target, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {'X-CSRFToken': csrfToken(), 'X-Requested-With': 'XMLHttpRequest'},
      body
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Metadata sync failed.');
    return data;
  }

  async function prepare(operation) {
    pendingOperation = operation;
    status.textContent = 'Reading the MP3 tags...';
    try {
      const data = operation === 'analyze_bpm' ? {rows: []} : await request('preview');
      const count = renderPreview(data.rows || []);
      const title = operation === 'from_mp3' ? 'Read MP3 into database'
        : operation === 'to_mp3' ? 'Write database into MP3' : 'Repair missing metadata';
      if (operation === 'analyze_bpm') {
        confirmTitle.textContent = 'Analyze BPM';
        confirmMessage.textContent = 'This will analyze the audio and save BPM, duration, and analysis status to the database.';
      } else {
        confirmTitle.textContent = title;
        confirmMessage.textContent = count
          ? `${count} field${count === 1 ? '' : 's'} differ. Review the comparison, then confirm the change.`
          : 'No text fields differ. Repair will only fill blank or UNKNOWN values.';
      }
      if (dialog.showModal) dialog.showModal();
      else if (window.confirm(confirmMessage.textContent)) apply();
      status.textContent = 'Comparison ready. Nothing has been changed yet.';
    } catch (error) {
      status.textContent = error.message;
    }
  }

  async function apply() {
    if (!pendingOperation) return;
    confirmButton.disabled = true;
    status.textContent = 'Saving metadata...';
    try {
      const data = await request(pendingOperation);
      status.textContent = data.message || 'Metadata saved.';
      window.setTimeout(() => window.location.reload(), 500);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      confirmButton.disabled = false;
      pendingOperation = '';
    }
  }

  panel.querySelectorAll('[data-operation]').forEach(button => {
    button.addEventListener('click', () => prepare(button.dataset.operation));
  });
  confirmButton?.addEventListener('click', event => {
    event.preventDefault();
    dialog.close();
    apply();
  });
});
