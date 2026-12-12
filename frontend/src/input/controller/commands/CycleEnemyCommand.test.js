import test from 'node:test';
import assert from 'node:assert/strict';
import { CycleEnemyCommand } from './CycleEnemyCommand.ts';

function setup() {
  const calls = { cycle: 0, prevent: 0 };
  const context = { onCycleEnemy: () => { calls.cycle++; } };
  const e = { preventDefault: () => { calls.prevent++; } };
  return { calls, context, e, cmd: new CycleEnemyCommand() };
}

test('CycleEnemyCommand only handles Tab', () => {
  const { cmd, context } = setup();
  assert.equal(cmd.canExecute('Tab', context), true);
  assert.equal(cmd.canExecute('KeyE', context), false);
});

test('CycleEnemyCommand cycles and prevents default on keydown', () => {
  const { cmd, context, e, calls } = setup();
  cmd.execute('Tab', context, true, e);
  assert.equal(calls.cycle, 1);
  assert.equal(calls.prevent, 1);
});

test('CycleEnemyCommand does nothing on keyup', () => {
  const { cmd, context, e, calls } = setup();
  cmd.execute('Tab', context, false, e);
  assert.equal(calls.cycle, 0);
  assert.equal(calls.prevent, 0);
});

test('CycleEnemyCommand tolerates a missing handler and event', () => {
  const cmd = new CycleEnemyCommand();
  assert.doesNotThrow(() => cmd.execute('Tab', {}, true));
});
