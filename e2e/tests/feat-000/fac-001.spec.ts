import { expect, test, type APIResponse } from '@playwright/test';
import { checkProcessListening, loadHealthCase } from '../../support/foundation';
import { origins } from '../../support/origins';

test('Request health directly from FastAPI without a session', { tag: ['@FEAT-000', '@FAC-001'] }, async ({ request }) => {
  const healthCase = loadHealthCase('FAC-001');
  let response: APIResponse;

  await test.step('Given the FastAPI process declared in the preview manifest is running', async () => {
    await checkProcessListening(origins.backend);
  });

  await test.step('When I send a GET request to /api/health directly on the FastAPI origin without a session', async () => {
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
