import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

function loadRunner() {
  const effects = [];
  const sandbox = {
    exports: {},
    window: { setTimeout, clearTimeout },
    require(name) {
      if (name === 'react/jsx-runtime') {
        return { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
      }
      if (name === 'react') {
        return {
          useState: (initial) => [initial, () => {}],
          useRef: (initial) => ({ current: initial }),
          useMemo: (fn) => fn(),
          useCallback: (fn) => fn,
          useEffect: (fn) => effects.push(fn),
        };
      }
      if (name.endsWith('/state-machine/utils')) {
        return {
          isAvatarState: (state) => ['avatar', 'live_avatar', 'roleplay'].includes(state?.type),
          isInteractiveState: (state) => ['question', 'roleplay', 'reflection', 'feedback'].includes(state?.type),
          sortStatesByOrder: (states) => [...states].sort((a, b) => a.order - b.order),
        };
      }
      return new Proxy({}, { get: (_, key) => key });
    },
  };
  const source = fs.readFileSync(new URL('../src/components/training/session-runner.tsx', import.meta.url), 'utf8');
  const output = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  vm.runInNewContext(output, sandbox);
  return { exports: sandbox.exports, effects };
}

function findNode(node, predicate) {
  if (!node || typeof node !== 'object') return null;
  if (predicate(node)) return node;
  const children = Array.isArray(node.props?.children) ? node.props.children : [node.props?.children];
  for (const child of children) {
    const found = findNode(child, predicate);
    if (found) return found;
  }
  return null;
}

test('training automation uses the requested video and microphone delays', () => {
  const { exports } = loadRunner();
  assert.equal(exports.VIDEO_AUTO_ADVANCE_DELAY_MS, 1000);
  assert.equal(exports.AUTOMATIC_MIC_DELAY_MS, 600);
});

test('video states autoplay real media and signal completion only when playback ends', () => {
  const { exports } = loadRunner();
  let ended = 0;
  const tree = exports.VideoStateContent({
    state: { id: 'video-1', type: 'video', mediaUrl: 'https://cdn.example/video.mp4' },
    onEnded: () => { ended += 1; },
  });
  const video = findNode(tree, (node) => node.type === 'video');
  assert.ok(video);
  assert.equal(video.props.autoPlay, true);
  assert.equal(video.props.controls, true);
  assert.equal(video.props.playsInline, true);
  assert.equal(video.props.preload, 'auto');
  assert.equal(ended, 0);
  video.props.onEnded();
  assert.equal(ended, 1);
});

test('a video placeholder is not auto-completed when no media was uploaded', () => {
  const { exports } = loadRunner();
  let ended = 0;
  const tree = exports.VideoStateContent({
    state: { id: 'video-1', type: 'video', mediaUrl: null },
    onEnded: () => { ended += 1; },
  });
  assert.equal(findNode(tree, (node) => node.type === 'video'), null);
  assert.equal(ended, 0);
});

test('video choice overlay collects an authored option without pausing playback', () => {
  const { exports } = loadRunner();
  let selected = '';
  const tree = exports.VideoStateContent({
    state: {
      id: 'case-video', type: 'video', prompt: 'Eceye nasil yanit verirsin?', mediaUrl: 'https://cdn.example/case.mp4',
      interactionConfig: {
        kind: 'video_choice_overlay', overlayAtSec: 0, requireAnswer: true,
        options: [{ value: 'A', label: 'Once dinlerim' }, { value: 'B', label: 'Hemen cozum oneririm' }],
      },
    },
    answerValue: '',
    onAnswerChange: (value) => { selected = value; },
  });
  const video = findNode(tree, (node) => node.type === 'video');
  const choiceOptions = findNode(tree, (node) => typeof node.type === 'function' && node.type.name === 'ChoiceOptions');
  assert.ok(video);
  assert.ok(choiceOptions);
  assert.deepEqual(choiceOptions.props.state.interactionConfig.options.map((option) => option.value), ['A', 'B']);
  assert.equal(video.props.autoPlay, true);
  assert.equal(typeof video.props.onTimeUpdate, 'function');
  choiceOptions.props.onChange('A');
  assert.equal(selected, 'A');
});

test('answered video overlays are included in the final answer set', () => {
  const { exports } = loadRunner();
  assert.equal(exports.isAnswerBearingState({
    id: 'case-video', type: 'video', completionRule: 'answered',
    interactionConfig: { kind: 'video_choice_overlay', options: [{ value: 'A', label: 'A' }] },
  }), true);
  assert.equal(exports.isAnswerBearingState({ id: 'plain-video', type: 'video', completionRule: 'viewed' }), false);
  assert.equal(exports.isWrittenAnswerState({ id: 'reflection', type: 'reflection', completionRule: 'answered' }), true);
  assert.equal(exports.isWrittenAnswerState({ id: 'avatar', type: 'live_avatar', avatarEnabled: true, completionRule: 'answered' }), false);
  assert.equal(exports.appendAnswerDraft('İlk yanıt', 'İkinci yanıt'), 'İlk yanıt\nİkinci yanıt');
  assert.equal(exports.getAcceptedVoiceTranscript({ type: 'committed_transcript', transcript: '  Sesli yanıt  ' }), 'Sesli yanıt');
  assert.equal(exports.getAcceptedVoiceTranscript({ type: 'final_transcript', transcript: 'Son yanıt' }), 'Son yanıt');
  assert.equal(exports.getAcceptedVoiceTranscript({ type: 'partial_transcript', transcript: 'yarım' }), '');
  assert.deepEqual(
    JSON.parse(JSON.stringify(exports.buildFinalizationAnswers(
      [
        { id: 'avatar', type: 'live_avatar', avatarEnabled: true, completionRule: 'answered' },
        { id: 'reflection', type: 'reflection', completionRule: 'answered' },
        { id: 'video', type: 'video', completionRule: 'viewed' },
      ],
      { avatar: 'Yazılı AI cevabı', reflection: 'Yansıtma cevabı', video: 'gönderilmemeli' },
    ))),
    [
      { stateId: 'avatar', answerText: 'Yazılı AI cevabı' },
      { stateId: 'reflection', answerText: 'Yansıtma cevabı' },
    ],
  );
});

function renderAutomationRunner({ state, mode, preparedOpening = null, startOpening, drafts = {} }) {
  const session = {
    id: 'session-1', currentStateId: state.id, completedStateIds: [], startedAt: 'now',
    usage: {}, status: 'in_progress', answers: [], feedback: [], skillScores: [],
  };
  const timers = new Map();
  const effects = [];
  let hook = 0;
  let timerId = 0;
  let completeCalls = 0;
  let moveCalls = 0;
  let restartCalls = 0;
  let routedTo = '';
  const callOrder = [];
  let microphoneCalls = 0;
  const stateValues = new Map([
    [0, session], [1, [state]], [2, { id: 'module-1', title: 'Training' }],
    [3, drafts],
    [11, mode], [15, true], [16, preparedOpening],
  ]);
  const stored = new Map([
    [`akademx10.sessionDraft.${session.id}`, JSON.stringify(drafts)],
    [`akademx10.sessionMode.${session.id}.${session.startedAt}`, mode],
    [`akademx10.finalizeKey.${session.id}`, 'finalize-key'],
  ]);
  const window = {
    sessionStorage: { getItem: (key) => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value), removeItem: (key) => stored.delete(key) },
    localStorage: { getItem: () => null },
    addEventListener() {}, removeEventListener() {},
    confirm: () => true,
    setTimeout(fn, ms) { const id = ++timerId; timers.set(id, { fn, ms }); return id; },
    clearTimeout(id) { timers.delete(id); },
  };
  class FakeWebSocket {
    constructor() { this.readyState = 0; }
    close() {}
  }
  FakeWebSocket.OPEN = 1;
  const navigator = {
    mediaDevices: {
      async getUserMedia() {
        microphoneCalls += 1;
        return { getTracks: () => [{ stop() {} }] };
      },
    },
  };
  const sandbox = {
    exports: {}, window, navigator, WebSocket: FakeWebSocket, AudioContext: class {}, performance: { now: () => 0 }, queueMicrotask: (fn) => fn(),
    require(name) {
      if (name === 'next/navigation') return { useRouter: () => ({ replace: (value) => { routedTo = value; } }) };
      if (name === 'react/jsx-runtime') {
        return { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
      }
      if (name === 'react') {
        return {
          useState(initial) { const index = hook++; return [stateValues.has(index) ? stateValues.get(index) : initial, () => {}]; },
          useRef: (initial) => ({ current: initial }), useMemo: (fn) => fn(), useCallback: (fn) => fn,
          useEffect: (fn) => effects.push(fn),
        };
      }
      if (name.endsWith('/state-machine/engine')) return {
        getCurrentState: () => state, getSessionProgress: () => ({ completed: 0, total: 2, percent: 0 }),
        canMoveNext: () => true, canMovePrevious: () => false,
      };
      if (name.endsWith('/state-machine/utils')) return {
        sortStatesByOrder: (items) => items,
        isAvatarState: (item) => ['avatar', 'live_avatar', 'roleplay'].includes(item?.type),
        isInteractiveState: () => true,
      };
      if (name.endsWith('/adapters/sessionAdapter')) return {
        cancelVoiceDelivery: async () => {},
        recordBrowserVoiceMetric: async () => {},
        completeCurrentState: async () => {
          completeCalls += 1;
          callOrder.push('complete');
          return { ...session, completedStateIds: [state.id] };
        },
        moveToNextState: async () => {
          moveCalls += 1;
          callOrder.push('next');
          return { ...session, currentStateId: 'state-2', completedStateIds: [state.id] };
        },
        restartLearnerSession: async (sessionId) => {
          restartCalls += 1;
          assert.equal(sessionId, session.id);
          return { ...session, id: 'session-2', startedAt: 'restarted-now' };
        },
        startVoiceOpening: startOpening,
      };
      if (name.endsWith('/api/errors')) return { ApiError: class ApiError extends Error {} };
      if (name.endsWith('/api/config')) return { API_BASE_URL: 'http://localhost:8000' };
      return new Proxy({}, { get: (_, key) => key });
    },
  };
  const source = fs.readFileSync(new URL('../src/components/training/session-runner.tsx', import.meta.url), 'utf8');
  const output = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  vm.runInNewContext(output, sandbox);
  const tree = sandbox.exports.SessionRunner({ sessionId: session.id });
  const nextButton = findNode(tree, (node) => node.type === 'Button' && Array.isArray(node.props?.children) && node.props.children.includes('Sonraki'));
  const restartButton = findNode(tree, (node) => node.type === 'Button' && Array.isArray(node.props?.children) && node.props.children.includes('Eğitimi baştan başlat'));
  return {
    tree, effects, timers,
    getCompleteCalls: () => completeCalls,
    getMoveCalls: () => moveCalls,
    getCallOrder: () => callOrder,
    getMicrophoneCalls: () => microphoneCalls,
    getRestartCalls: () => restartCalls,
    getLocation: () => routedTo,
    clickNext: () => nextButton.props.onClick(),
    clickRestart: () => restartButton.props.onClick(),
    getStoredDrafts: () => stored.get(`akademx10.sessionDraft.${session.id}`),
    getStoredValue: (key) => stored.get(key),
  };
}

test('explicit restart clears browser session data only after resetting the exact session', async () => {
  const harness = renderAutomationRunner({
    state: { id: 'reflection-1', type: 'reflection', order: 1, title: 'Yansıtma', estimatedMin: 1, completionRule: 'answered' },
    mode: 'text',
    drafts: { 'reflection-1': 'Kaydedilmiş yanıt' },
  });

  await harness.clickRestart();

  assert.equal(harness.getRestartCalls(), 1);
  assert.equal(harness.getLocation(), '/learner/session/session-2');
  assert.equal(harness.getStoredDrafts(), undefined);
  assert.equal(harness.getStoredValue('akademx10.sessionMode.session-1.now'), undefined);
  assert.equal(harness.getStoredValue('akademx10.finalizeKey.session-1'), undefined);
});

test('Next persists and completes a written answer state before moving', async () => {
  const harness = renderAutomationRunner({
    state: { id: 'reflection-1', type: 'reflection', order: 1, title: 'Yansıtma', estimatedMin: 1, completionRule: 'answered' },
    mode: 'text',
    drafts: { 'reflection-1': 'Bu davranışı yarın uygulayacağım.' },
  });

  await harness.clickNext();

  assert.equal(harness.getCompleteCalls(), 1);
  assert.equal(harness.getMoveCalls(), 1);
  assert.deepEqual(harness.getCallOrder(), ['complete', 'next']);
  assert.match(harness.getStoredDrafts(), /yarın uygulayacağım/);
});

test('Next blocks an empty written answer state', async () => {
  const harness = renderAutomationRunner({
    state: { id: 'reflection-1', type: 'reflection', order: 1, title: 'Yansıtma', estimatedMin: 1, completionRule: 'answered' },
    mode: 'text',
  });

  await harness.clickNext();

  assert.equal(harness.getCompleteCalls(), 0);
  assert.equal(harness.getMoveCalls(), 0);
});

test('video end completes the state, waits one second, then advances exactly once', async () => {
  const harness = renderAutomationRunner({
    state: { id: 'video-1', type: 'video', order: 1, title: 'Video', estimatedMin: 2, mediaUrl: 'https://cdn.example/video.mp4' },
    mode: 'text',
  });
  const dynamicState = findNode(harness.tree, (node) => typeof node.type === 'function' && node.type.name === 'DynamicStateContent');
  const videoState = dynamicState.type(dynamicState.props);
  const videoTree = videoState.type(videoState.props);
  const video = findNode(videoTree, (node) => node.type === 'video');
  await video.props.onEnded();
  await video.props.onEnded();
  assert.equal(harness.getCompleteCalls(), 1);
  assert.equal(harness.getMoveCalls(), 0);
  assert.deepEqual([...harness.timers.values()].map((timer) => timer.ms), [1000]);
  const [{ fn }] = harness.timers.values();
  fn();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(harness.getMoveCalls(), 1);
});

test('voice opening schedules one microphone start only after playback resolves and unmount cancels it', async () => {
  let resolveOpening;
  const opening = new Promise((resolve) => { resolveOpening = resolve; });
  const harness = renderAutomationRunner({
    state: { id: 'avatar-1', type: 'avatar', order: 1, title: 'AI', estimatedMin: 2, avatarEnabled: true },
    mode: 'voice',
    preparedOpening: { key: 'session-1:avatar-1:0', id: 'prepared-1' },
    startOpening: () => opening,
  });
  const openingCleanup = harness.effects[7]();
  assert.equal(harness.timers.size, 0);
  resolveOpening({ assistantText: 'Merhaba Ece. Hazır mısın?', conversationComplete: false, avatarSessionActive: false });
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual([...harness.timers.values()].map((timer) => timer.ms), [600]);
  const [[timerId, timer]] = harness.timers.entries();
  harness.timers.delete(timerId);
  timer.fn();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(harness.getMicrophoneCalls(), 1);
  harness.effects[1]()();
  assert.equal(harness.timers.size, 0);
  openingCleanup();
});
