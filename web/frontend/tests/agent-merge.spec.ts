import { test, expect } from '@playwright/test';
import path from 'node:path';
const output = path.resolve(__dirname, '../../runtime');
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('ecg_ai_welcome_v1', JSON.stringify({ version: 1, completed: true }));
    localStorage.setItem('ecg_ai_hunter_tutorial_v1', 'completed');
  });
});

test('Merged snapshot exposes six healthy real models and saved RL policies', async ({ request }) => {
  const health = await request.get('/api/health'); expect(health.status()).toBe(200);
  expect((await health.json()).models_loaded).toBe(6);
  const response = await request.get('/api/rl/policies'); expect(response.status()).toBe(200);
  const policies = (await response.json()).policies;
  expect(policies.some((p: any) => p.algorithm === 'double_dqn')).toBeTruthy();
});

test('Merged Agent executes tools, validates evidence and replays actual Q values', async ({ page, request }) => {
  const errors: string[] = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto('/');
  await page.getByRole('link', { name: '智能 Agent', exact: true }).click();
  await expect(page).toHaveURL(/\/agent$/);
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('heading', { name: '智能心电 Agent', exact: true })).toBeVisible();
  await page.getByRole('combobox', { name: 'Agent策略' }).click();
  await page.getByTitle('fixed_fusion', { exact: true }).click();
  await page.getByRole('button', { name: '开始分析', exact: true }).click();
  await expect(page.getByRole('heading', { name: '工具证据摘要', exact: true })).toBeVisible();
  await expect(page.getByText('分类完成', { exact: true })).toBeVisible();
  await expect(page.getByText('报告完成', { exact: true })).toBeVisible();
  await expect(page.getByText('任务要求已满足', { exact: true })).toBeVisible();
  await expect(page.locator('.agent-comparison')).toContainText('current_rr_s');
  const policies = (await (await request.get('/api/rl/policies')).json()).policies;
  const policy = policies.find((p: any) => p.algorithm === 'double_dqn');
  await page.getByRole('combobox', { name: 'Agent策略' }).click(); await page.getByTitle(policy.policy_id, { exact: true }).click();
  await page.getByRole('button', { name: '开始分析', exact: true }).click();
  await expect(page.getByRole('img', { name: '实时动作Q值' }).locator('canvas')).toBeVisible();
  await expect(page.getByRole('button', { name: '开始分析', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: '同拍策略比较', exact: true }).click();
  const comparison = page.locator('section.agent-comparison').filter({
    has: page.getByRole('heading', { name: '同一心拍的策略路径', exact: true }),
  });
  await expect(comparison.locator('b')).toHaveText(['rule', /^dqn_/, /^double_dqn_/, /^qr_dqn_/]);
  await expect(comparison.getByText(/^成本 \d+\.\d+ \/ [\d.]+ ms$/)).toHaveCount(4);
  await expect(page.getByRole('heading', { name: '同拍多策略同步回放' })).toBeVisible();
  await page.screenshot({ path: path.join(output, 'agent.png'), fullPage: true });
  await page.locator('.agent-top a[href="/experience-lab"]').click();
  await expect(page.getByRole('tab', { name: 'Agent 双轨对比' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('Merged research labs display saved measurements and support narrow screens', async ({ page }) => {
  await page.goto('/rl-lab'); await page.waitForLoadState('networkidle');
  await expect(page.getByRole('heading', { name: 'Reinforcement Learning Lab', exact: true })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Q Loss' }).locator('canvas')).toBeVisible();
  await page.goto('/agent-lab'); await page.waitForLoadState('networkidle');
  await expect(page.getByRole('heading', { name: 'Agent Research Lab', exact: true })).toBeVisible();
  await expect(page.getByRole('img', { name: '策略动作转移热图' }).locator('canvas').first()).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 }); await page.goto('/agent'); await page.waitForLoadState('networkidle');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await page.screenshot({ path: path.join(output, 'agent-mobile.png'), fullPage: true });
});

test('Merged legacy routes retain the ECG workspace, rhythm research and game', async ({ page }) => {
  const errors: string[] = []; page.on('pageerror', e => errors.push(e.message));
  for (const route of ['/dashboard', '/ai-detection', '/experiments', '/rhythm-lab', '/interactive-lab/heartbeat-hunter']) {
    const response = await page.goto(route); expect(response?.status()).toBe(200);
    await page.waitForLoadState('networkidle'); await expect(page.locator('.platform-main')).toBeVisible();
  }
  expect(errors).toEqual([]);
});
