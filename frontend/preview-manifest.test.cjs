const { expect, test } = require('@jest/globals');

const manifest = require('../buildiq.preview.json');
const { scripts } = require('./package.json');

/** 7b563d5152934cd5b52f957b44723f15 TASK-002 AC-002: Verify preview entries and the dev script. */
test('declares the FastAPI and React processes in the v1 preview manifest', () => {
  expect(manifest).toStrictEqual({
    version: 1,
    processes: [
      {
        type: 'fastapi',
        workdir: 'backend',
        entrypoint: 'api.main:app',
        healthPath: '/api/health',
      },
      { type: 'react', workdir: 'frontend' },
    ],
  });
  expect(scripts.dev).toMatch(/^vite(?:\s|$)/);
});
