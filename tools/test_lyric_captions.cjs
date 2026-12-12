const test = require('node:test');
const assert = require('node:assert/strict');
const {group, active, draw} = require('../static/home/js/lyric-captions.js');

test('stable phrases preserve words and break at pauses and size limits', () => {
  const words = Array.from({length: 10}, (_, i) => ({text: 'word' + i, start: i, end: i + .5}));
  const cues = group(words);
  assert.equal(cues.length, 2);
  assert.equal(cues[0].length, 8);
  assert.deepEqual(cues.flat(), words);
  assert.equal(active(cues, .2), active(cues, 3.2));
  assert.deepEqual(active(cues, 12), []);
  assert.equal(group([{text:'one', start:0, end:1},{text:'two',start:3,end:4}]).length, 2);
  assert.deepEqual(group([]), []);
});

test('caption mode is a stable phrase; karaoke highlights only the active word', () => {
  global.document = {
    createDocumentFragment: () => ({children:[], append(node){this.children.push(node);}}),
    createElement: tag => ({tag, textContent:''}),
  };
  const element = {replaceChildren(fragment){this.children=fragment.children;}};
  const cues = group([{text:'Not',start:1,end:2},{text:'perfect',start:2,end:3}]);
  draw(element,cues,1.5,'captions');
  assert.deepEqual(element.children.map(n=>n.tag), ['span','span']);
  draw(element,cues,2.5,'karaoke');
  assert.deepEqual(element.children.map(n=>n.tag), ['span','mark']);
  assert.equal(element.children.map(n=>n.textContent).join(''), 'Not perfect ');
  draw(element,cues,4,'karaoke');
  assert.equal(element.children.length, 0);
  delete global.document;
});
