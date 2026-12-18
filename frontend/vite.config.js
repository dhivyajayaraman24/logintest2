import process from 'node:process';

import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig(({ command, isPreview }) => {
  const config = { plugins: [react()] };

  if (command === 'serve' && !isPreview) {
    const target = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000';
    config.server = {
      proxy: {
        '^/api(?:/|\\?|$)': target,
        '^/auth/callback(?:\\?|$)': target,
      },
    };
  }

  return config;
});
