import { defineConfig } from '@playwright/test';
import production from './playwright.production.config';
import studio from './playwright.studio.config';
export default defineConfig({
  ...studio,
  testMatch: [...(studio.testMatch as string[]), 'production.spec.ts', 'submission.spec.ts'],
  webServer: { ...(production.webServer as any),
    command: 'python -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8132 --log-level warning',
    timeout: 180000,
  },
  reporter: [['list'], ['json', { outputFile: process.env.ECG_TEST_RESULTS || 'test-results-submission.json' }]],
});


