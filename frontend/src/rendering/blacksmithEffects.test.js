import test from 'node:test';
import assert from 'node:assert/strict';
import { tickBlacksmithForge, forgetBlacksmithForge } from './blacksmithEffects';
import { getMobEntry } from './mobAnimations';

const entry = getMobEntry({ name: 'Blacksmith' });
const anim = entry.anims.idle;
const loopMs = (anim.frames.length / anim.fps) * 1000;

function setup() {
  const plays = [];
  const audio = { play: (...args) => plays.push(args) };
  const particlesRef = { current: [] };
  const mob = { id: 'bs1', renderPos: { x: 10, y: 5 } };
  const tick = (now, kind = 'idle', heroPos = { x: 7, y: 9 }) =>
    tickBlacksmithForge({ mob, sel: { kind, anim }, now, particlesRef, heroPos, entry, audio });
  return { plays, particlesRef, tick };
}

test('first tick records the loop without firing', () => {
  forgetBlacksmithForge('bs1');
  const { plays, particlesRef, tick } = setup();
  tick(loopMs * 3.2);
  assert.equal(particlesRef.current.length, 0);
  assert.equal(plays.length, 0);
});

test('crossing a loop boundary fires once with 3 specks and a distance-scaled EVOKE', () => {
  forgetBlacksmithForge('bs1');
  const { plays, particlesRef, tick } = setup();
  tick(loopMs * 3.2);
  tick(loopMs * 3.8);
  assert.equal(particlesRef.current.length, 0);
  tick(loopMs * 4.1);
  assert.equal(particlesRef.current.length, 3);
  assert.deepEqual(plays, [['EVOKE', 0.8, 0, 0.2 / 4]]);
  tick(loopMs * 4.5);
  assert.equal(particlesRef.current.length, 3);
});

test('jumping several loops fires once', () => {
  forgetBlacksmithForge('bs1');
  const { plays, particlesRef, tick } = setup();
  tick(loopMs * 1.2);
  tick(loopMs * 5.5);
  assert.equal(particlesRef.current.length, 3);
  assert.equal(plays.length, 1);
});

test('non-idle animation never fires, and run to idle does not fire immediately', () => {
  forgetBlacksmithForge('bs1');
  const { plays, particlesRef, tick } = setup();
  tick(loopMs * 1.2);
  tick(loopMs * 2.2, 'run');
  tick(loopMs * 2.5, 'idle');
  assert.equal(particlesRef.current.length, 0);
  assert.equal(plays.length, 0);
});

test('forget resets so the next tick only records', () => {
  forgetBlacksmithForge('bs1');
  const { particlesRef, tick } = setup();
  tick(loopMs * 1.2);
  forgetBlacksmithForge('bs1');
  tick(loopMs * 2.2);
  assert.equal(particlesRef.current.length, 0);
});

test('distance below one is clamped and unknown hero skips the sound', () => {
  forgetBlacksmithForge('bs1');
  const { plays, particlesRef, tick } = setup();
  tick(loopMs * 1.2, 'idle', { x: 10, y: 5 });
  tick(loopMs * 2.2, 'idle', { x: 10, y: 5 });
  assert.deepEqual(plays, [['EVOKE', 0.8, 0, 0.2]]);
  tick(loopMs * 3.2, 'idle', null);
  assert.equal(particlesRef.current.length, 6);
  assert.equal(plays.length, 1);
});
