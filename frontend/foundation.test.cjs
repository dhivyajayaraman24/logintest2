const process = require('node:process');
const { Readable, Writable } = require('node:stream');
const { finished } = require('node:stream/promises');

const { afterEach, expect, jest: jestApi, test } = require('@jest/globals');

jestApi.mock('react-dom/client', () => ({ createRoot: jestApi.fn() }));
jestApi.mock('@vitejs/plugin-react', () => () => ({ name: 'react-plugin' }));
jestApi.mock('vite', () => ({ defineConfig: (configure) => configure }));

const { StrictMode } = require('react');
const { createRoot } = require('react-dom/client');

const { default: configureVite } = require('./vite.config.js');

afterEach(() => {
  jestApi.restoreAllMocks();
});

function renderLogin(showRetry) {
  const container = {};
  const render = jestApi.fn();
  const getElementById = jestApi.fn().mockReturnValue(container);
  const querySelector = jestApi.fn().mockReturnValue(showRetry ? {} : null);
  createRoot.mockReturnValue({ render });
  globalThis.document = { getElementById, querySelector };

  try {
    let markup;
    jestApi.isolateModules(() => {
      const { renderToStaticMarkup } = require('react-dom/server');
      require('./src/main.jsx');
      expect(render).toHaveBeenCalledTimes(1);
      const [[shell]] = render.mock.calls;
      expect(shell.type).toBe(StrictMode);
      markup = renderToStaticMarkup(shell);
    });

    expect(getElementById).toHaveBeenCalledWith('root');
    expect(querySelector).toHaveBeenCalledWith('meta[name="login-retry"][content="1"]');
    expect(createRoot).toHaveBeenCalledWith(container);
    return markup;
  } finally {
    createRoot.mockClear();
    delete globalThis.document;
  }
}

function registerGateway(config, transformIndexHtml) {
  const gateway = config.plugins.find(({ name }) => name === 'fastapi-page-gateway');
  gateway.configureServer({ config, transformIndexHtml });
  return Object.entries(config.server.proxy)[0];
}

async function proxyResponse({ statusCode, headers, body, method, transformIndexHtml }) {
  const config = { ...configureVite({ command: 'serve' }), root: __dirname };
  const [, options] = registerGateway(config, transformIndexHtml);
  const proxy = { on: jestApi.fn() };
  options.configure(proxy);
  const [[event, handleResponse]] = proxy.on.mock.calls;
  expect(event).toBe('proxyRes');

  const upstream = Object.assign(Readable.from([body]), {
    statusCode, headers, rawHeaders: Object.entries(headers).flat(),
  });
  const chunks = [];
  const response = new Writable({
    write(chunk, encoding, callback) {
      chunks.push(chunk.toString());
      callback();
    },
  });
  response.writeHead = jestApi.fn();
  const completion = finished(response);
  await handleResponse(upstream, { url: '/login?retry=1', method }, response);
  await completion;
  return { body: chunks.join(''), writeHead: response.writeHead };
}

/** 88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-006: Verify both views and native GET navigation. */
test.each([false, true])('renders credential-free same-tab navigation with retry=%s', (showRetry) => {
  const markup = renderLogin(showRetry);
  expect(markup).toContain('Employee sign-in</h1>');
  expect(markup).toContain('Use your existing company account to access the application.');
  expect(markup).toContain('href="/api/auth/login">Sign in');
  expect(markup).not.toMatch(/<(?:form|input)\b|\btarget=/u);
  expect(markup.includes('class="login-retry"')).toBe(showRetry);
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-007: Verify the described retry and enabled link. */
test('exposes the generic retry message before a fresh sign-in action', () => {
  const markup = renderLogin(true);
  const retryId = markup.match(/aria-describedby="([^"]+)"/u)?.[1];
  expect(retryId).toBeTruthy();
  expect(markup).toContain(`id="${retryId}" class="login-retry"`);
  const retryMessage = 'Sign-in did not complete. Select Sign in to try again.';
  const action = 'href="/api/auth/login">Sign in';
  expect(markup).toContain(retryMessage);
  expect(markup).toContain(action);
  expect(markup.indexOf(retryMessage)).toBeLessThan(markup.indexOf(action));
  expect(markup).not.toContain('aria-disabled');
  expect(markup).not.toContain('Opening company sign-in');
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-002 AC-002: Verify same-origin proxy routes. */
test.each([
  [undefined, 'http://127.0.0.1:8000'],
  ['http://127.0.0.1:9000', 'http://127.0.0.1:9000'],
])('proxies API, callback and document requests to %s', (target, expected) => {
  jestApi.replaceProperty(process, 'env', { ...process.env });
  if (target === undefined) {
    delete process.env.API_PROXY_TARGET;
  } else {
    process.env.API_PROXY_TARGET = target;
  }

  const config = configureVite({ command: 'serve', isPreview: false });
  const [pattern, options] = registerGateway(config);
  expect(config.appType).toBe('custom');
  expect(options.target).toBe(expected);
  expect(options.headers).toEqual({ 'X-Login-Shell-Mode': 'vite' });

  const headers = { accept: 'text/html' };
  ['/api/health', '/auth/callback?code=fixture', '/login?retry=1', '/', '/private', '/index.html']
    .forEach((url) => {
      expect(new RegExp(pattern, 'u').test(url)).toBe(true);
      expect(options.bypass({ url, headers })).toBeUndefined();
    });
  expect(options.bypass({ url: '/src/main.jsx', headers })).toBeUndefined();
  expect(options.bypass({ url: '/src/main.jsx', headers: {
    'sec-fetch-dest': 'document',
  } })).toBeUndefined();
  expect(options.bypass({ url: '/src/main.jsx', headers: {} })).toBe('/src/main.jsx');
  expect(options.bypass({ url: '/missing', headers: { accept: '*/*' } })).toBeUndefined();
});

test.each([
  { command: 'build', isPreview: false },
  { command: 'serve', isPreview: true },
])('omits the development proxy for %o', (environment) => {
  expect(configureVite(environment)).not.toHaveProperty('server');
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-006: Render FastAPI's selected view in dev. */
test.each([
  ['GET', ''],
  ['GET', '<meta name="login-retry" content="1">'],
  ['HEAD', ''],
])('composes the selected development shell for %s and fragment %s', async (method, fragment) => {
  const transformIndexHtml = jestApi.fn().mockResolvedValue('<html>Transformed login</html>');
  const response = await proxyResponse({
    statusCode: 200,
    headers: { 'x-login-shell-fragment': '1' },
    body: fragment,
    method,
    transformIndexHtml,
  });

  expect(transformIndexHtml).toHaveBeenCalledWith(
    '/index.html',
    expect.stringContaining(`${fragment}</head>`),
    '/login?retry=1',
  );
  expect(transformIndexHtml.mock.calls[0][1].includes('name="login-retry"')).toBe(Boolean(fragment));
  expect(response.writeHead).toHaveBeenCalledWith(200, expect.objectContaining({
    'Cache-Control': 'no-store',
    'Content-Type': 'text/html; charset=utf-8',
  }));
  expect(response.body).toBe(method === 'HEAD' ? '' : '<html>Transformed login</html>');
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-006: Preserve FastAPI routing decisions. */
test.each([
  [200, { 'content-type': 'text/plain' }, 'upstream body'],
  [303, { location: '/' }, ''],
])('passes through unmarked backend responses (%s)', async (statusCode, headers, body) => {
  const transformIndexHtml = jestApi.fn();
  const response = await proxyResponse({ statusCode, headers, body, transformIndexHtml });
  expect(transformIndexHtml).not.toHaveBeenCalled();
  expect(response.writeHead).toHaveBeenCalledWith(statusCode, Object.entries(headers).flat());
  expect(response.body).toBe(body);
});

/** 88aab01b795d488e9fc3026a22e4edcb TASK-004 AC-006: Fail closed if dev transformation fails. */
test('returns a generic uncached error when the shell cannot be transformed', async () => {
  const response = await proxyResponse({
    statusCode: 200,
    headers: { 'x-login-shell-fragment': '1' },
    body: '',
    method: 'GET',
    transformIndexHtml: jestApi.fn().mockRejectedValue(new Error('private template error')),
  });
  expect(response.writeHead).toHaveBeenCalledWith(503, { 'Cache-Control': 'no-store' });
  expect(response.body).toBe('Page unavailable.');
});
