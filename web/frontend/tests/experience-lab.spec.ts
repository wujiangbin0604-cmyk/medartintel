import { test, expect } from '@playwright/test';
import path from 'node:path';
test.beforeEach(async ({ page }) => { await page.addInitScript(() => { localStorage.setItem('ecg_ai_welcome_v1', JSON.stringify({ version: 1, completed: true })); localStorage.setItem('ecg_ai_hunter_tutorial_v1', 'completed'); }); });

for (const width of [1440, 390]) {
  test(`真实研究数据、六个工作区与双轨 ${width}`, async ({ page, request }) => {
    const errors: string[] = []; page.on('pageerror', e => errors.push(e.message));
    await page.setViewportSize({ width, height: 1000 });
    const overview = await (await request.get('/api/experience/overview')).json();
    await page.goto('/experience-lab'); await page.waitForLoadState('networkidle');
    await expect(page.getByRole('heading', { name: '经验认知实验室', exact: true })).toBeVisible();
    await expect(page.locator('.experience-stats')).toContainText(overview.trajectory_count.toLocaleString('en-US'));
    await page.screenshot({ path: path.resolve(__dirname, `../../runtime/experience_${width}.png`), fullPage: true });
    await page.getByRole('tab', { name: 'LLM 发现工作台' }).click();
    await expect(page.getByText('实际工具事件流', { exact: true })).toBeVisible();
    await page.getByRole('tab', { name: '经验知识图谱' }).click();
    await expect(page.getByText('状态条件与决策建议', { exact: true })).toBeVisible();
    await page.getByRole('tab', { name: '独立验证中心' }).click();
    const knowledge = await (await request.get('/api/experience/knowledge')).json();
    if (knowledge.items.length) {
      await page.getByRole('button', { name: knowledge.items[0].experience_id, exact: true }).click();
      await expect(page.getByText(`经验完整证据 · ${knowledge.items[0].experience_id}`, { exact: true })).toBeVisible();
      await page.keyboard.press('Escape');
    }
    await page.getByRole('tab', { name: 'Agent 双轨对比' }).click();
    await page.getByRole('button', { name: '运行同拍双轨', exact: true }).click();
    await expect(page.getByRole('img', { name: '双轨对比真实 ECG 波形' })).toBeVisible();
    await page.getByRole('button', { name: /单步/ }).click();
    await expect(page.locator('.experience-lane').first().locator('li')).toHaveCount(1);
    await page.getByRole('tab', { name: '经验经济性' }).click();
    await expect(page.getByText('假设估算 / 非实测总费用', { exact: true })).toBeVisible();
    await expect(page.getByRole('img', { name: '准确率成本 Pareto 与 Macro-F1' })).toBeVisible();
    const extent = await page.evaluate(() => ({ viewport: innerWidth, page: document.documentElement.scrollWidth }));
    expect(extent.page).toBeLessThanOrEqual(extent.viewport + 1);
    expect(errors).toEqual([]);
  });
}

test('原平台路由与模型健康保持可用', async ({ page, request }) => {
  const health = await request.get('/api/health'); expect(health.status()).toBe(200);
  expect((await health.json()).models_loaded).toBe(6);
  for (const route of ['/dashboard', '/ai-detection', '/experiments', '/rhythm-lab', '/interactive-lab/heartbeat-hunter']) {
    const response = await page.goto(route); expect(response?.status()).toBe(200);
    await page.waitForLoadState('networkidle'); await expect(page.locator('.platform-main')).toBeVisible();
  }
});
