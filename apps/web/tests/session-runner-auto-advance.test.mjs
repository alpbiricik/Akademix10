import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

function autoAdvanceHarness({ mode = 'text', hasNext = true, rejectFirstMove = false } = {}) {
  const currentState = { id: 'state-1', type: 'avatar', order: 1, title: 'Practice', estimatedMin: 2 };
  const nextState = { id: 'state-2', type: 'question', order: 2, title: 'Next', estimatedMin: 2 };
  const session = {
    id: 'session-1', currentStateId: currentState.id, completedStateIds: [currentState.id],
    usage: { totalDurationMin: 4 }, status: 'in_progress', answers: [], feedback: [], skillScores: [],
  };
  let hook = 0;
  let timerId = 0;
  let moveCalls = 0;
  let releaseMove;
  const movePending = new Promise((resolve) => { releaseMove = resolve; });
  const effects = [];
  const timers = new Map();
  const listeners = new Map();
  const stateValues = new Map([[0, session], [1, [currentState, nextState]], [6, 'complete'], [11, mode]]);
  const window = {
    sessionStorage: { getItem: () => null, setItem() {} },
    addEventListener(name, listener) { listeners.set(name, listener); },
    removeEventListener(name, listener) { if (listeners.get(name) === listener) listeners.delete(name); },
    setTimeout(fn, ms) { const id = ++timerId; timers.set(id, { fn, ms }); return id; },
    clearTimeout(id) { timers.delete(id); },
  };
  const sandbox = {
    exports: {}, window, performance: { now: () => 0 }, queueMicrotask() {},
    require(name) {
      if (name === 'next/navigation') return { useRouter: () => ({ replace() {} }) };
      if (name === 'react/jsx-runtime') return { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
      if (name === 'react') return {
        useState(initial) { const index = hook++; return [stateValues.has(index) ? stateValues.get(index) : initial, () => {}]; },
        useRef: (initial) => ({ current: initial }), useMemo: (fn) => fn(), useCallback: (fn) => fn,
        useEffect(fn) { effects.push(fn); },
      };
      if (name.endsWith('/state-machine/engine')) return {
        getCurrentState: () => currentState, getSessionProgress: () => ({ completed: 1, total: 2, percent: 50 }),
        canMoveNext: () => hasNext, canMovePrevious: () => false,
      };
      if (name.endsWith('/state-machine/utils')) return {
        sortStatesByOrder: (items) => items, isAvatarState: (state) => state?.type === 'avatar', isInteractiveState: () => true,
      };
      if (name.endsWith('/adapters/sessionAdapter')) return {
        moveToNextState: async () => {
          moveCalls += 1;
          if (rejectFirstMove && moveCalls === 1) throw new Error('move failed');
          if (!rejectFirstMove) await movePending;
          return { ...session, currentStateId: nextState.id };
        },
      };
      if (name.endsWith('/api/errors')) return { ApiError: class ApiError extends Error {} };
      return new Proxy({}, { get: (_, key) => key });
    },
  };

  const source = fs.readFileSync(new URL('../src/components/training/session-runner.tsx', import.meta.url), 'utf8');
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText, sandbox);
  const tree = sandbox.exports.SessionRunner({ sessionId: session.id });
  const nodes = [];
  function visit(node) {
    if (Array.isArray(node)) return node.forEach(visit);
    if (!node || typeof node !== 'object') return;
    nodes.push(node);
    visit(node.props?.children);
  }
  visit(tree);
  const nextButton = nodes.find((node) => node.type === 'Button' && Array.isArray(node.props?.children) && node.props.children.includes('Sonraki'));

  // The sixth effect is the focused auto-advance effect; earlier effects cover loading and state cleanup.
  const cleanup = effects[5]();
  return {
    timers,
    cleanup,
    firePageHide: () => listeners.get('pagehide')?.(),
    runAutoEffect: () => effects[5](),
    fireTimer() {
      const [id, timer] = timers.entries().next().value;
      timers.delete(id);
      timer.fn();
    },
    clickNext: () => nextButton.props.onClick(),
    getMoveCalls: () => moveCalls,
    releaseMove,
  };
}

test('text completion waits three seconds and schedules only once across rerenders', () => {
  const harness = autoAdvanceHarness({ mode: 'text' });
  harness.runAutoEffect();
  assert.deepEqual([...harness.timers.values()].map((timer) => timer.ms), [3000]);
  assert.equal(harness.timers.size, 1);
});

test('voice completion waits two seconds after the playback-complete status', () => {
  const harness = autoAdvanceHarness({ mode: 'voice' });
  assert.deepEqual([...harness.timers.values()].map((timer) => timer.ms), [2000]);
});

test('last state does not schedule an automatic transition', () => {
  const harness = autoAdvanceHarness({ hasNext: false });
  assert.equal(harness.timers.size, 0);
});

test('timer cleanup cancels navigation and transition lock prevents duplicate requests', async () => {
  const cancelled = autoAdvanceHarness();
  cancelled.firePageHide();
  assert.equal(cancelled.timers.size, 0);
  cancelled.cleanup();

  const active = autoAdvanceHarness();
  const [{ fn }] = active.timers.values();
  active.fireTimer();
  fn();
  assert.equal(active.getMoveCalls(), 1);
  active.releaseMove();
  await Promise.resolve();
});

test('failed automatic move does not retry and releases the lock for manual Next', async () => {
  const harness = autoAdvanceHarness({ rejectFirstMove: true });
  harness.fireTimer();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(harness.getMoveCalls(), 1);
  assert.equal(harness.timers.size, 0);

  harness.runAutoEffect();
  assert.equal(harness.timers.size, 0);
  await harness.clickNext();
  assert.equal(harness.getMoveCalls(), 2);
});
