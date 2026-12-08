import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const projectRoot = path.resolve(__dirname, '../../..');
const screenshotDir = path.join(projectRoot, 'results/rl_agent/validation/screenshots/round2-routes');
const routes = [
  '/dashboard',
  '/agent',
  '/rl-lab',
  '/agent-lab',
  '/rhythm-lab',
  '/ai-inference',
  '/experiments',
  '/interactive-lab',
];

test('Round2 page routes render and save review screenshots', async ({ page }) => {
  fs.mkdirSync(screenshotDir, { recursive: true });
  for (const route of routes) {
    const response = await page.goto(route, { waitUntil: 'domcontentloaded' });
    expect(response, 'missing HTTP response for ' + route).not.toBeNull();
    expect(response!.status(), route + ' returned an HTTP error').toBeLessThan(400);
    await page.waitForLoadState('networkidle');
    const bodyText = await page.locator('body').innerText();
    expect(bodyText.trim().length, route + ' rendered an empty body').toBeGreaterThan(5);
    const slug = route.slice(1).replaceAll('/', '-') || 'root';
    await page.screenshot({ path: path.join(screenshotDir, slug + '.png'), fullPage: true });
  }
});

