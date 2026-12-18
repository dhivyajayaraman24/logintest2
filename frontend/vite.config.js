import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import process from 'node:process';
import { pipeline } from 'node:stream';
import { text } from 'node:stream/consumers';

import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const devAssetPaths = [
  /^\/(?:@react-refresh|@vite\/client)$/u,
  /^\/@id\//u,
  /^\/src\/.*\.(?:jsx?|css)$/u,
  /^\/node_modules\/(?:\.vite\/deps\/|vite\/dist\/client\/env\.mjs$)/u,
];

function bypass(request) {
  const path = request.url.split('?')[0];
  const isDocument = request.headers['sec-fetch-dest'] === 'document'
    || request.headers.accept?.includes('text/html');
  return !isDocument && devAssetPaths.some((asset) => asset.test(path))
    ? request.url : undefined;
}

async function sendLoginShell(vite, request, response, upstream) {
  const template = await readFile(resolve(vite.config.root, 'index.html'), 'utf8');
  const fragment = await text(upstream);
  const html = template.replace('</head>', () => `${fragment}</head>`);
  const transformed = await vite.transformIndexHtml('/index.html', html, request.url);
  response.writeHead(200, {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store',
    'Referrer-Policy': 'no-referrer',
  });
  response.end(request.method === 'HEAD' ? undefined : transformed);
}

function developmentGateway(target) {
  return {
    name: 'fastapi-page-gateway',
    configureServer(vite) {
      vite.config.server.proxy['^/'] = {
        target,
        bypass,
        headers: { 'X-Login-Shell-Mode': 'vite' },
        selfHandleResponse: true,
        configure(proxy) {
          proxy.on('proxyRes', async (upstream, request, response) => {
            if (upstream.statusCode === 200 && upstream.headers['x-login-shell-fragment'] === '1') {
              try {
                await sendLoginShell(vite, request, response, upstream);
              } catch {
                response.writeHead(503, { 'Cache-Control': 'no-store' });
                response.end('Page unavailable.');
              }
              return;
            }
            response.writeHead(upstream.statusCode, upstream.rawHeaders);
            pipeline(upstream, response, () => {});
          });
        },
      };
    },
  };
}

export default defineConfig(({ command, isPreview }) => {
  const config = { appType: 'custom', publicDir: false, plugins: [react()] };

  if (command === 'serve') {
    const target = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000';
    if (isPreview) {
      config.preview = { proxy: { '^/': target } };
    } else {
      config.server = { proxy: {} };
      config.plugins.push(developmentGateway(target));
    }
  }

  return config;
});
