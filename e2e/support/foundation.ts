import { readFileSync } from 'node:fs';
import { createConnection } from 'node:net';
import { resolve } from 'node:path';
import { origins } from './origins';

type HealthCase = {
  id: string;
  target: keyof typeof origins;
  method: string;
  path: string;
  status: number;
  body: { status: string };
};

export function loadHealthCase(facId: string) {
  const seed: { health_cases: HealthCase[]; scenarios: Record<string, string[]> } = JSON.parse(
    readFileSync(resolve(__dirname, '../fixtures/feat-000-foundation.seed.json'), 'utf8'),
  );
  const caseIds = seed.scenarios[facId];
  const healthCase = seed.health_cases.find(({ id }) => id === caseIds?.[0]);
  if (caseIds?.length !== 1 || !healthCase) {
    throw new Error(`Expected one health case in the foundation seed for ${facId}`);
  }
  return healthCase;
}

export function checkProcessListening(origin: string) {
  const { hostname, port } = new URL(origin);
  return new Promise<void>((resolveConnection, rejectConnection) => {
    const socket = createConnection({ host: hostname, port: Number(port) });
    socket.once('error', rejectConnection);
    socket.once('connect', () => {
      socket.destroy();
      resolveConnection();
    });
  });
}
