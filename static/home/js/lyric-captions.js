(function (root) {
  // Keep phrase boundaries consistent with the karaoke MP4 renderer.
  function group(words) {
    const cues = [];
    let line = [], length = 0;
    for (const word of words) {
      if (line.length && (line.length >= 8 || length + word.text.length > 48 || word.start - line[line.length - 1].end > 1.2)) {
        cues.push(line); line = []; length = 0;
      }
      line.push(word); length += word.text.length + 1;
    }
    if (line.length) cues.push(line);
    return cues;
  }
  function active(cues, time) {
    return cues.find(line => time >= line[0].start && time < line[line.length - 1].end) || [];
  }
  function draw(element, cues, time, mode) {
    const line = active(cues, time);
    const fragment = document.createDocumentFragment();
    line.forEach(word => {
      const singing = mode === 'karaoke' && time >= word.start && time < word.end;
      const span = document.createElement(singing ? 'mark' : 'span');
      span.textContent = word.text + ' ';
      fragment.append(span);
    });
    element.replaceChildren(fragment);
  }
  const api = {group, active, draw};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.LabMunkzCaptions = api;
})(typeof window === 'undefined' ? {} : window);
