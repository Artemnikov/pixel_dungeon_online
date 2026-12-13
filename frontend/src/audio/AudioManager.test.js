import test from 'node:test';
import assert from 'node:assert/strict';
import { AudioManager, SOUND_ALIASES } from './AudioManager';

function makeTestableAudioManager() {
  const manager = new AudioManager();
  manager.audioCtx = { state: 'running', resume() {} };
  manager.masterGain = { gain: { value: 1 } };
  const playedBuffers = [];
  const tones = [];
  const noises = [];
  manager.playSoundBuffer = (buffer, rate) => {
    playedBuffers.push({ buffer, rate });
  };
  manager.playTone = (...args) => {
    tones.push(args);
  };
  manager.playNoise = (...args) => {
    noises.push(args);
  };
  return { manager, playedBuffers, tones, noises };
}

test('SOUND_ALIASES maps MINE and EVOKE to loaded fallback sound keys', () => {
  assert.equal(SOUND_ALIASES.MINE, 'ROCKS');
  assert.equal(SOUND_ALIASES.EVOKE, 'MELD');
});

test('MINE and EVOKE play aliased audio buffers when available', () => {
  const { manager, playedBuffers } = makeTestableAudioManager();
  const rocksBuf = { id: 'rocks' };
  const meldBuf = { id: 'meld' };
  manager.loadedSounds.ROCKS = rocksBuf;
  manager.loadedSounds.MELD = meldBuf;

  manager.play('MINE', 1.1);
  manager.play('EVOKE', 0.9);

  assert.deepEqual(playedBuffers, [
    { buffer: rocksBuf, rate: 1.1 },
    { buffer: meldBuf, rate: 0.9 },
  ]);
});

test('MINE and EVOKE prefer dedicated buffers if loaded', () => {
  const { manager, playedBuffers } = makeTestableAudioManager();
  const mineBuf = { id: 'mine' };
  const rocksBuf = { id: 'rocks' };
  manager.loadedSounds.MINE = mineBuf;
  manager.loadedSounds.ROCKS = rocksBuf;

  manager.play('MINE');
  assert.deepEqual(playedBuffers, [{ buffer: mineBuf, rate: 1.0 }]);
});

test('MINE and EVOKE fall back to synthesized audio when buffers are not loaded', () => {
  const { manager, playedBuffers, tones, noises } = makeTestableAudioManager();

  manager.play('MINE');
  assert.equal(playedBuffers.length, 0);
  assert.ok(tones.length > 0 && noises.length > 0, 'MINE should synthesize fallback sound');

  const tonesBeforeEvoke = tones.length;
  manager.play('EVOKE');
  assert.ok(tones.length > tonesBeforeEvoke, 'EVOKE should synthesize fallback sound');
});
