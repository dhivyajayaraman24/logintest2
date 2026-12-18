import { expect, test, type APIResponse } from '@playwright/test';
import { checkProcessListening, loadHealthCase } from '../../support/foundation';
import { origins } from '../../support/origins';

test('Request FastAPI health through the frontend development origin', { tag: ['@FEAT-000', '@FAC-002'] }, async ({ request }) => {
  const healthCase = loadHealthCase('FAC-002');
  let response: APIResponse;

  await test.step('Given the FastAPI and frontend development processes declared in the preview manifest are running', async () => {
    await Promise.all([checkProcessListening(origins.backend), checkProcessListening(origins.frontend)]);
  });

  await test.step('When I send a GET request to /api/health on the frontend development origin without a session', async () => {
    response = await request.fetch(new URL(healthCase.path, origins[healthCase.target]).href, {
      method: healthCase.method,
      maxRedirects: 0,
    });
  });

  await test.step('Then the response status is 200 and the JSON body is {"status":"ok"}', async () => {
    expect(response.status()).toBe(healthCase.status);
    expect(await response.json()).toStrictEqual(healthCase.body);
  });
});
