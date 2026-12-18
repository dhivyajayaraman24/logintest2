const process = require('node:process');

const { afterEach, expect, jest: jestApi, test } = require('@jest/globals');

jestApi.mock('react-dom/client', () => ({ createRoot: jestApi.fn() }));
jestApi.mock('@vitejs/plugin-react', () => () => ({ name: 'react-plugin' }));
jestApi.mock('vite', () => ({ defineConfig: (configure) => configure }));

const { StrictMode } = require('react');
const { createRoot } = require('react-dom/client');
const { renderToStaticMarkup } = require('react-dom/server');

const { default: configureVite } = require('./vite.config.js');

afterEach(() => {
  jestApi.restoreAllMocks();
});

test('mounts the empty React shell in StrictMode', () => {
  const container = {};
  const render = jestApi.fn();
  const getElementById = jestApi.fn().mockReturnValue(container);
  createRoot.mockReturnValue({ render });
  globalThis.document = { getElementById };

  try {
    require('./src/main.jsx');

    expect(getElementById).toHaveBeenCalledWith('root');
    expect(createRoot).toHaveBeenCalledWith(container);
    expect(render).toHaveBeenCalledTimes(1);
    const [[shell]] = render.mock.calls;
    expect(shell.type).toBe(StrictMode);
    expect(renderToStaticMarkup(shell)).toBe('');
  } finally {
    delete globalThis.document;
  }
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-002 AC-002: Verify same-origin proxy routes. */
test.each([
  [undefined, 'http://127.0.0.1:8000'],
  ['http://127.0.0.1:9000', 'http://127.0.0.1:9000'],
])('proxies the development API and callback to %s', (target, expected) => {
  jestApi.replaceProperty(process, 'env', { ...process.env });
  if (target === undefined) {
    delete process.env.API_PROXY_TARGET;
  } else {
    process.env.API_PROXY_TARGET = target;
  }

  expect(configureVite({ command: 'serve', isPreview: false }).server.proxy)
    .toEqual({
      '^/api(?:/|\\?|$)': expected,
      '^/auth/callback(?:\\?|$)': expected,
    });
});

test.each([
  { command: 'build', isPreview: false },
  { command: 'serve', isPreview: true },
])('omits the development proxy for %o', (environment) => {
  expect(configureVite(environment)).not.toHaveProperty('server');
});
