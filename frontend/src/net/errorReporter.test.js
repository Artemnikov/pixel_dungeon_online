import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import {
  installGlobalErrorHandlers,
  reportClientError,
  resetErrorReporterState,
} from './errorReporter.ts';

beforeEach(() => {
  resetErrorReporterState();
});

test('reportClientError posts expected JSON payload to /api/client-error', () => {
  const calls = [];
  const fetchImpl = (url, init) => {
    calls.push({ url, init });
    return Promise.resolve({ ok: true });
  };

  reportClientError(
    {
      source: 'ErrorBoundary',
      message: '  Cannot read property x  ',
      stack: 'Error: Cannot read property x\n    at App.jsx:10:5',
      component_stack: '\n    in App',
      context: 'MainMenu',
    },
    {
      apiBaseUrl: 'https://api.example.com/',
      fetchImpl,
      now: () => 1_000,
    },
  );

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'https://api.example.com/api/client-error');
  assert.equal(calls[0].init.method, 'POST');
  assert.equal(calls[0].init.keepalive, true);
  assert.deepEqual(calls[0].init.headers, { 'Content-Type': 'application/json' });

  const body = JSON.parse(calls[0].init.body);
  assert.equal(body.source, 'ErrorBoundary');
  assert.equal(body.message, 'Cannot read property x');
  assert.equal(body.stack, 'Error: Cannot read property x\n    at App.jsx:10:5');
  assert.equal(body.component_stack, '\n    in App');
  assert.equal(body.context, 'MainMenu');
});

test('reportClientError ignores empty messages', () => {
  let count = 0;
  const fetchImpl = () => {
    count += 1;
    return Promise.resolve({ ok: true });
  };

  reportClientError(
    { source: 'window.error', message: '   ' },
    { apiBaseUrl: 'https://api.example.com', fetchImpl },
  );

  assert.equal(count, 0);
});

test('reportClientError deduplicates identical (source, message) within 60s and allows distinct errors', () => {
  const calls = [];
  const fetchImpl = (url, init) => {
    calls.push({ url, init });
    return Promise.resolve({ ok: true });
  };

  let clock = 10_000;
  const opts = {
    apiBaseUrl: 'https://api.example.com',
    fetchImpl,
    now: () => clock,
  };

  reportClientError({ source: 'window.error', message: 'Boom!' }, opts);
  clock += 10_000;
  reportClientError({ source: 'window.error', message: 'Boom!' }, opts);
  reportClientError({ source: 'window.error', message: 'Different!' }, opts);
  reportClientError({ source: 'ErrorBoundary', message: 'Boom!' }, opts);

  assert.equal(calls.length, 3);

  clock += 60_000;
  reportClientError({ source: 'window.error', message: 'Boom!' }, opts);
  assert.equal(calls.length, 4);
});

test('reportClientError stops sending after 10 reports per session', () => {
  let count = 0;
  const fetchImpl = () => {
    count += 1;
    return Promise.resolve({ ok: true });
  };

  for (let i = 0; i < 15; i += 1) {
    reportClientError(
      { source: 'window.error', message: `Unique error #${i}` },
      { apiBaseUrl: 'https://api.example.com', fetchImpl, now: () => 1_000 + i },
    );
  }

  assert.equal(count, 10);
});

test('installGlobalErrorHandlers captures error and unhandledrejection events and is idempotent', () => {
  const listeners = new Map();
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;

  const fetchCalls = [];
  globalThis.fetch = (url, init) => {
    fetchCalls.push({ url, init });
    return Promise.resolve({ ok: true });
  };

  globalThis.window = {
    location: { href: 'https://game.example.com/play' },
    addEventListener(type, fn) {
      const list = listeners.get(type) ?? [];
      list.push(fn);
      listeners.set(type, list);
    },
    removeEventListener(type, fn) {
      const list = listeners.get(type) ?? [];
      listeners.set(
        type,
        list.filter((item) => item !== fn),
      );
    },
  };

  let uninstall;
  try {
    uninstall = installGlobalErrorHandlers();
    const secondUninstall = installGlobalErrorHandlers();
    assert.equal(secondUninstall, uninstall);
    assert.equal(listeners.get('error')?.length, 1);
    assert.equal(listeners.get('unhandledrejection')?.length, 1);

    const err = new Error('Canvas crash');
    listeners.get('error')[0]({
      message: 'Uncaught Error: Canvas crash',
      error: err,
      filename: 'renderer.js',
      lineno: 42,
      colno: 7,
    });

    listeners.get('unhandledrejection')[0]({
      reason: new Error('Socket timeout'),
    });

    listeners.get('unhandledrejection')[0]({
      reason: 'plain string rejection',
    });

    assert.equal(fetchCalls.length, 3);

    const firstBody = JSON.parse(fetchCalls[0].init.body);
    assert.equal(firstBody.source, 'window.error');
    assert.equal(firstBody.message, 'Uncaught Error: Canvas crash');
    assert.equal(firstBody.stack, err.stack);
    assert.equal(firstBody.context, 'renderer.js:42:7');
    assert.equal(firstBody.url, 'https://game.example.com/play');

    const secondBody = JSON.parse(fetchCalls[1].init.body);
    assert.equal(secondBody.source, 'unhandledrejection');
    assert.equal(secondBody.message, 'Socket timeout');
    assert.ok(typeof secondBody.stack === 'string' && secondBody.stack.length > 0);

    const thirdBody = JSON.parse(fetchCalls[2].init.body);
    assert.equal(thirdBody.source, 'unhandledrejection');
    assert.equal(thirdBody.message, 'plain string rejection');
    assert.equal(thirdBody.stack, undefined);

    uninstall();
    assert.equal(listeners.get('error')?.length, 0);
    assert.equal(listeners.get('unhandledrejection')?.length, 0);
  } finally {
    if (uninstall) {
      uninstall();
    }
    if (prevWindow === undefined) {
      delete globalThis.window;
    } else {
      globalThis.window = prevWindow;
    }
    if (prevFetch === undefined) {
      delete globalThis.fetch;
    } else {
      globalThis.fetch = prevFetch;
    }
  }
});

test('reportClientError swallows rejected and synchronously throwing fetch calls safely', async () => {
  const rejectingFetch = () => Promise.reject(new Error('Network offline'));

  assert.doesNotThrow(() => {
    reportClientError(
      { source: 'window.error', message: 'Offline error' },
      { apiBaseUrl: 'https://api.example.com', fetchImpl: rejectingFetch },
    );
  });

  await new Promise((resolve) => setTimeout(resolve, 10));

  const throwingFetch = () => {
    throw new Error('Sync failure');
  };

  assert.doesNotThrow(() => {
    reportClientError(
      { source: 'window.error', message: 'Sync error' },
      { apiBaseUrl: 'https://api.example.com', fetchImpl: throwingFetch },
    );
  });
});
