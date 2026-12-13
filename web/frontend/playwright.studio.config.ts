import { defineConfig } from '@playwright/test';
import production from './playwright.production.config';

export default defineConfig({
  ...production,
  use: { ...production.use, actionTimeout: 12000 },
  testMatch: ['welcome-onboarding.spec.ts', 'studio.spec.ts', 'experience-lab.spec.ts', 'agent-v3.spec.ts', 'agent-merge.spec.ts'],
  outputDir: './test-results-studio',
  timeout: 60_000,
  expect: { timeout: 12_000 },
});
