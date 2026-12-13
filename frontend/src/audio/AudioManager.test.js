import test from 'node:test';
import assert from 'node:assert/strict';
import { AudioManager } from './AudioManager';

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

test('MINE and EVOKE play their own loaded buffers', () => {
  const { manager, playedBuffers } = makeTestableAudioManager();
  const mineBuf = { id: 'mine' };
  const rocksBuf = { id: 'rocks' };
  const meldBuf = { id: 'meld' };
  const evokeBuf = { id: 'evoke' };
  manager.loadedSounds.MINE = mineBuf;
  manager.loadedSounds.ROCKS = rocksBuf;
  manager.loadedSounds.MELD = meldBuf;
  manager.loadedSounds.EVOKE = evokeBuf;

  manager.play('MINE', 1.1);
  manager.play('EVOKE', 0.9);

  assert.deepEqual(playedBuffers, [
    { buffer: mineBuf, rate: 1.1 },
    { buffer: evokeBuf, rate: 0.9 },
  ]);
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

function makeGainRoutingManager() {
  const manager = new AudioManager();
  const connections = [];
  const masterGain = { gain: { value: 1 } };
  manager.masterGain = masterGain;
  manager.audioCtx = {
    state: 'running',
    resume() {},
    createBufferSource: () => ({
      playbackRate: {},
      connect(target) { connections.push({ from: 'source', to: target }); },
      start() {},
    }),
    createGain: () => {
      const gain = { gain: { value: 1 }, connect(target) { connections.push({ from: gain, to: target }); } };
      return gain;
    },
  };
  return { manager, connections, masterGain };
}

test('play with volume routes the source through a gain node into the master gain', () => {
  const { manager, connections, masterGain } = makeGainRoutingManager();
  manager.loadedSounds.EVOKE = { id: 'evoke' };
  manager.play('EVOKE', 0.8, 0, 0.05);
  assert.equal(connections.length, 2);
  const gain = connections[0].to;
  assert.equal(gain.gain.value, 0.05);
  assert.equal(connections[1].from, gain);
  assert.equal(connections[1].to, masterGain);
});

test('play at default volume connects the source straight to the master gain', () => {
  const { manager, connections, masterGain } = makeGainRoutingManager();
  manager.loadedSounds.EVOKE = { id: 'evoke' };
  manager.play('EVOKE', 0.8);
  assert.deepEqual(connections, [{ from: 'source', to: masterGain }]);
});
