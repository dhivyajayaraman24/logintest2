import { defineConfig, devices } from '@playwright/test';
import { origins } from './support/origins';

export default defineConfig({
  testDir: './tests',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: origins.frontend,
    headless: true,
    trace: 'on',
    screenshot: 'on',
    video: 'on',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'venv=../e2e/.tmp/backend-venv; '
        + '(test -f "$venv/.dependencies-installed" || '
        + '(python3 -m venv "$venv" && "$venv/bin/python" -m pip install -r requirements.txt '
        + '&& touch "$venv/.dependencies-installed")) && '
        + 'PYTHONDONTWRITEBYTECODE=1 exec "$venv/bin/python" -m uvicorn api.main:app --host 127.0.0.1 --port 8000',
      cwd: '../backend',
      url: `${origins.backend}/api/health`,
      reuseExistingServer: false,
      timeout: 180000,
    },
    {
      command: '(test -x node_modules/.bin/vite || npm ci --include=dev) && '
        + 'npm run dev -- --host 127.0.0.1 --port 5173 --strictPort',
      cwd: '../frontend',
      env: { API_PROXY_TARGET: origins.backend },
      url: origins.frontend,
      reuseExistingServer: false,
      timeout: 180000,
    },
  ],
});
