import test from 'node:test';
import assert from 'node:assert/strict';
import { isAwaitingMyInput } from './TurnStateSync';

const turn = (order) => ({ is_my_turn: true, turn: 1, order });

test('isAwaitingMyInput: no turn state', () => {
  assert.equal(isAwaitingMyInput(null, 'me'), false);
  assert.equal(isAwaitingMyInput(undefined, 'me'), false);
});

test('isAwaitingMyInput: missing player id or order', () => {
  assert.equal(isAwaitingMyInput(turn([{ id: 'me', kind: 'player', needs_input: true }]), null), false);
  assert.equal(isAwaitingMyInput({ is_my_turn: true, turn: 1 }, 'me'), false);
});

test('isAwaitingMyInput: own entry needs input', () => {
  assert.equal(isAwaitingMyInput(turn([{ id: 'me', kind: 'player', needs_input: true }]), 'me'), true);
});

test('isAwaitingMyInput: own entry does not need input', () => {
  assert.equal(isAwaitingMyInput(turn([{ id: 'me', kind: 'player', needs_input: false }]), 'me'), false);
});

test('isAwaitingMyInput: only another player needs input', () => {
  const order = [
    { id: 'me', kind: 'player', needs_input: false },
    { id: 'other', kind: 'player', needs_input: true },
  ];
  assert.equal(isAwaitingMyInput(turn(order), 'me'), false);
});

test('isAwaitingMyInput: matching id with non-player kind', () => {
  assert.equal(isAwaitingMyInput(turn([{ id: 'me', kind: 'mob', needs_input: true }]), 'me'), false);
});

test('isAwaitingMyInput: no own entry', () => {
  assert.equal(isAwaitingMyInput(turn([{ id: 'other', kind: 'player', needs_input: true }]), 'me'), false);
});
