/* Version 1 wire format: HTTPS viewer URL + #1. + unpadded base64url UTF-8 JSON.
 * JSON: [title, [[button label, destination], ...]]. No fetching or persistence.
 */
(function (root) {
  'use strict';
  const prefix = 'https://labmunkz.com/q/#1.';
  const invalid = () => { throw new Error('Invalid Tiny Page'); };
  const text = (value, max) => typeof value === 'string' && value.trim().length > 0 &&
    value.length <= max && !/[\u0000-\u001f\u007f-\u009f]/u.test(value);

  function address(value) {
    if (typeof value !== 'string' || /\s|[\u0000-\u001f\u007f-\u009f]/u.test(value)) invalid();
    if (/^(sms|tel):\+[1-9][0-9]{6,14}$/.test(value)) return value;
    if (/^mailto:[A-Za-z0-9._+-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$/.test(value)) return value;
    if (!/^https?:\/\//i.test(value) || value.includes('\\')) invalid();
    const url = new URL(value);
    if (!url.hostname || url.username || url.password || !['http:', 'https:'].includes(url.protocol)) invalid();
    return url.href;
  }

  function decode(fragment) {
    if (typeof fragment !== 'string' || !/^#1\.[A-Za-z0-9_-]+$/.test(fragment) ||
        prefix.length + fragment.length - 3 > 800) invalid();
    const encoded = fragment.slice(3);
    const binary = atob(encoded.replace(/-/g, '+').replace(/_/g, '/'));
    const bytes = Uint8Array.from(binary, c => c.charCodeAt(0));
    const data = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
    if (!Array.isArray(data) || data.length !== 2 || !text(data[0], 60) ||
        !Array.isArray(data[1]) || data[1].length < 1 || data[1].length > 6) invalid();
    return {title: data[0], links: data[1].map(row => {
      if (!Array.isArray(row) || row.length !== 2 || !text(row[0], 40)) invalid();
      return {label: row[0], address: address(row[1])};
    })};
  }

  function show() {
    const heading = document.getElementById('heading');
    const links = document.getElementById('links');
    const notice = document.getElementById('notice');
    links.replaceChildren();
    try {
      const page = decode(location.hash);
      heading.textContent = page.title;
      notice.textContent = 'Choose a link below. Links are provided by the card creator.';
      for (const link of page.links) {
        const button = document.createElement('a');
        button.className = 'link';
        button.href = link.address;
        button.rel = 'noopener noreferrer';
        const label = document.createElement('strong');
        label.dir = 'auto';
        label.textContent = link.label;
        const destination = document.createElement('span');
        destination.dir = 'ltr';
        destination.textContent = link.address;
        button.append(label, destination);
        links.append(button);
      }
    } catch (_) {
      heading.textContent = 'Open a Tiny Page QR';
      notice.textContent = 'This link is incomplete, unsupported or too large. Scan the full QR again, or ask its creator for a new code.';
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {decode, address};
  if (typeof document !== 'undefined') {
    show();
    root.addEventListener('hashchange', show);
  }
})(globalThis);
