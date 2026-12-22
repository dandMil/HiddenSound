// Run with Node 18+ or pass the path to a trusted, exported listening room.
// Exercise the actual player script and its scheduling, without a browser or audio device.
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');

function fixture(template, count) {
  const tracks = Array.from({ length: count }, (_, i) => ({
    key: String(i), name: 'Mix ' + i, original: -12 - i, truePeak: -1, level: -13 - i, bars: [.1, .2],
  }));
  const config = {
    length: 19, start: count === 2 ? 0 : 8.5, loop: count !== 2,
    cues: [[0, 'Intro'], [8, 'Hook'], [18.75, 'Tail']],
    target: -18, tracks,
    loops: count === 2 ? [] : [null, { target: -16, gains: tracks.map((_, i) => -i) }, null],
  };
  // Fake 48 kHz frames, including encoder delay. The decoder below checks frame boundaries.
  const frame = Buffer.alloc(960);
  frame.set([0xff, 0xfb, 0xe4]);
  const frames = frame.toString('base64').repeat(Math.ceil((config.length * 48000 + 1105) / 1152));
  const audio = tracks.map((_, i) => '<script type="application/octet-stream" id="audio' + i + '">' + frames + '</script>');
  return template.replace('<!--EMBED-->', audio.join('\n')).replace('__CONFIG__', JSON.stringify(config));
}

function element() {
  return {
    setAttribute(k, v) { this[k] = v; }, children: [], append(...xs) { this.children.push(...xs); },
    style: { setProperty() {} }, getContext: () => ({ clearRect() {}, fillRect() {} }),
    clientHeight: 100, clientWidth: 665,
  };
}
const wait = () => new Promise(resolve => setImmediate(resolve));

async function check(html) {
  const js = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const cfg = JSON.parse(js.match(/=\s*(\{.*"tracks":.*\});/)[1]);
  const n = cfg.tracks.length;
  const e = {}, listeners = {}, gains = [], starts = [];
  for (const [, id] of html.matchAll(/ id="([^"]+)"/g)) e[id] = element();
  for (const [, id, body] of html.matchAll(/ id="(audio\d+)">([^<]+)</g)) e[id].textContent = body;
  const document = { getElementById: id => e[id], createElement: element, documentElement: element() };
  const css = html.match(/<style>([\s\S]*?)<\/style>/)[1];
  const palette = new Map([...css.matchAll(/(--[\w-]+):\s*([^;}]+)/g)].map(([, key, value]) => [key, value]));
  const getComputedStyle = () => ({ getPropertyValue: key => palette.get(key) });
  const node = { connect() {}, disconnect() {} };
  class AudioContext {
    currentTime = 10;
    state = 'running';
    createGain() {
      const gain = { cancelAndHoldAtTime() {}, linearRampToValueAtTime(v) { this.value = v; },
        setValueAtTime(v) { this.value = v; } };
      const output = { ...node, gain };
      gains.push(output);
      return output;
    }
    createBuffer(numberOfChannels, length, sampleRate) {
      return { numberOfChannels, length, sampleRate, getChannelData: () => new Float32Array(length) };
    }
    async decodeAudioData(buf) {
      assert.equal(buf.byteLength % 960, 0);
      assert.deepEqual([...new Uint8Array(buf, 0, 3)], [0xff, 0xfb, 0xe4]);
      return this.createBuffer(2, buf.byteLength / 960 * 1152, 48000);
    }
    createBufferSource() {
      return { ...node, stop() {}, start(time, offset) { starts.push({ time, offset, loop: this.loop }); } };
    }
  }
  const window = { AudioContext, getComputedStyle, addEventListener: (k, fn) => { listeners[k] = fn; } };
  vm.runInNewContext(js, { window, document, getComputedStyle, atob, console,
    requestAnimationFrame: () => 12, cancelAnimationFrame() {} });
  const key = key => listeners.keydown({ key, preventDefault() {} });

  function checkLevels(section) {
    const local = cfg.loops[section];
    cfg.tracks.forEach((track, i) => {
      const expected = local ? local.gains[i] : cfg.target - track.level;
      assert(Math.abs(20 * Math.log10(gains[i * 2 + 1].gain.value) - expected) < 1e-6);
    });
    assert(e.status.textContent.includes(local ? 'Loop matched' : 'Song matched'));
  }

  assert.equal(e.versions.children.length, n);
  assert.equal(e.cues.children.length, cfg.cues.length);
  assert.equal(e.versions.children[n - 1]['aria-pressed'], 'true');
  assert.equal(starts.length, 0);
  assert.equal(e.seek.value, cfg.start);
  assert.equal(e.loop['aria-pressed'], String(cfg.loop));
  key('k');
  await wait();
  assert(starts.length >= n);
  for (const start of starts.slice(0, n)) assert.deepEqual(start, starts[0]);
  checkLevels(cfg.loop ? cfg.cues.findLastIndex(([time]) => time <= cfg.start) : -1);
  const scheduled = starts.length;
  for (let i = 0; i < n; i++) {
    key(String(i + 1));
    assert.equal(e.versions.children[i]['aria-pressed'], 'true');
    for (let j = 0; j < n; j++) assert.equal(gains[2 + j * 2].gain.value, Number(i === j));
  }
  await wait();
  assert.equal(starts.length, scheduled, 'Switching versions must not restart playback');
  key('m');
  assert.equal(gains[0].channelCount, 1);
  key('m');
  assert.equal(gains[0].channelCount, 2);

  if (!cfg.loop) { key('l'); await wait(); }
  e.cues.children.at(-1).onclick();
  await wait();
  assert.equal(starts.at(-1).loop, true);
  checkLevels(cfg.cues.length - 1);
  key('l');
  await wait();
  e.seek.value = cfg.length - .24;
  e.seek.onchange();
  await wait();
  assert.equal(starts.at(-1).loop, false);
  checkLevels(-1);
  key('l');
  await wait();
  e.home.onclick();
  await wait();
  assert.equal(e.loop['aria-pressed'], 'false');
  checkLevels(-1);
  key('k');
  assert.equal(e.position.textContent, '0:00');
  console.log('OK · ' + n + ' versions, synchronized switching, mono, loops, levels, seeking and full song');
}

async function main() {
  if (process.argv[2]) return check(readFileSync(process.argv[2], 'utf8'));
  const template = readFileSync(join(__dirname, '../services/listening_room/room.html'), 'utf8');
  for (const count of [2, 4, 6]) await check(fixture(template, count));
}
main().catch(err => { console.error(err); process.exitCode = 1; });
