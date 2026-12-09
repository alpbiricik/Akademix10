import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

function loadEngine() {
  const sandbox = {
    exports: {},
    require(name) {
      if (name.endsWith('/state-machine/utils')) return { sortStatesByOrder: (states) => [...states].sort((a, b) => a.order - b.order) };
      return {};
    },
  };
  const source = fs.readFileSync(new URL('../src/lib/state-machine/engine.ts', import.meta.url), 'utf8');
  const output = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  vm.runInNewContext(output, sandbox);
  return sandbox.exports;
}

test('choice navigation resolves the selected authored branch and branch rejoins the common state', () => {
  const engine = loadEngine();
  const states = [
    { id: 'choice', moduleId: 'm1', order: 1, navigationConfig: { optionNextStateIds: { A: 'feedback-a', B: 'feedback-b' } } },
    { id: 'feedback-a', moduleId: 'm1', order: 2, navigationConfig: { defaultNextStateId: 'common' } },
    { id: 'feedback-b', moduleId: 'm1', order: 3, navigationConfig: { defaultNextStateId: 'common' } },
    { id: 'common', moduleId: 'm1', order: 4 },
  ];
  assert.equal(engine.getNextState({ currentStateId: 'choice' }, states, 'B').id, 'feedback-b');
  assert.equal(engine.getNextState({ currentStateId: 'choice' }, states), null);
  assert.equal(engine.getNextState({ currentStateId: 'feedback-a' }, states).id, 'common');
  assert.equal(engine.getPreviousState({ currentStateId: 'feedback-b', completedStateIds: ['choice'] }, states).id, 'choice');
  assert.equal(engine.getPreviousState({ currentStateId: 'common', completedStateIds: ['choice', 'feedback-b'] }, states).id, 'feedback-b');
});

test('states without authored navigation keep their linear next state', () => {
  const engine = loadEngine();
  const states = [{ id: 'one', order: 1 }, { id: 'two', order: 2 }];
  assert.equal(engine.getNextState({ currentStateId: 'one' }, states).id, 'two');
});
