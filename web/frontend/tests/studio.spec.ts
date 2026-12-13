import { test, expect, type Page } from '@playwright/test';
import type { PlaybackSegment } from '../src/types/ecg';
import fs from 'node:fs';

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true });
}
async function segment(page: Page, route: string) {
  const response = page.waitForResponse(
    (r) => r.url().includes('/api/ecg/playback/segment?') && r.status() === 200,
  );
  await page.goto(route);
  const data: PlaybackSegment = await (await response).json();
  await expect(page.locator('.trace-grid')).toBeVisible();
  return data;
}
const errors: string[] = [];
test.beforeEach(async ({ page }) => {
  errors.length = 0;
  page.on('pageerror', (e) => errors.push(e.message));
});
test.afterEach(() => expect(errors).toEqual([]));

test('interactive heart, beat selection and analysis preserve real sample', async ({ page }) => {
  const data = await segment(page, '/');
  const frame = () =>
    page.locator('.heart-scene canvas').evaluate((el: HTMLCanvasElement) => el.toDataURL().slice(-15000));
  const a = await frame();
  await expect.poll(async () => (await frame()) !== a).toBe(true);
  await button(page, '暂停心脏动画').click();
  await expect(button(page, '继续心脏动画')).toBeVisible();
  await page.evaluate(
    () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
  );
  const still = await frame();
  await page.mouse.move(0, 0);
  expect((await frame()) === still).toBe(true);
  await button(page, '继续心脏动画').click();
  const b = data.annotations.filter((a) => a.within_task)[5];
  const grid = page.locator('.trace-grid');
  const bounds = (await grid.boundingBox())!;
  await grid.click({
    position: {
      x: ((b.time_seconds - data.start_sec) / data.duration_sec) * bounds.width,
      y: bounds.height / 2,
    },
  });
  await expect(page.locator('.beat-note')).toContainText(b.time_seconds.toFixed(2));
  const go = page.getByRole('link', { name: '开始分析' });
  await expect(go).toHaveAttribute('href', new RegExp('sample=' + b.annotation_sample));
  await go.click();
  await expect(page.locator('.inspector strong')).toHaveText(b.time_seconds.toFixed(3) + ' s');
  const cnn = b.predictions!.find((p) => p.model_id === 'cnn_1d')!;
  await expect(page.locator('.inspector-line').last()).toContainText(
    (cnn.class_probabilities[cnn.predicted_class] * 100).toFixed(1) + '%',
  );
});

test('zoom, pin, overlay, export and compare the same beat', async ({ page }) => {
  await segment(page, '/analysis');
  await button(page, '放大波形').click();
  await expect(page.getByLabel('平移波形窗口')).toBeEnabled();
  await page.getByLabel('平移波形窗口').fill('2.5');
  await button(page, '恢复全段').click();
  await button(page, '固定心拍').click();
  await button(page, '下一拍').click();
  await button(page, '固定心拍').click();
  await button(page, '叠加对比').click();
  await expect(page.locator('.pins-body>.strip svg path')).toHaveCount(3);
  await button(page, '移除心拍 A').click();
  await expect(page.locator('.pin')).toHaveCount(1);
  const file = page.waitForEvent('download');
  await button(page, '导出报告').click();
  const report = JSON.parse(fs.readFileSync(await (await file).path(), 'utf8'));
  const time = report.beat.time_seconds.toFixed(3) + ' s';
  await expect(page.locator('.inspector strong')).toHaveText(time);
  await page.getByText('对比三个模型', { exact: true }).click();
  await expect(page.locator('.compare-note')).toContainText(time);
  await expect(page.locator('.model-row')).toHaveCount(3);
});

test('only real model disagreements are marked, jump wraps, scrub and speed work', async ({ page }) => {
  const d = await segment(page, '/replay');
  const cues = d.annotations.filter(
    (a) => a.predictions?.length === 3 && new Set(a.predictions.map((p) => p.predicted_class)).size > 1,
  );
  expect(cues.length).toBeGreaterThan(1);
  await expect(page.locator('.scrubber .cue')).toHaveCount(cues.length);
  for (const b of [...cues, cues[0]]) {
    await expect(page.locator('.compare-note')).toContainText(b.time_seconds.toFixed(3));
    for (const [i, p] of b.predictions!.entries()) {
      const row = page.locator('.model-row').nth(i);
      await expect(row.locator('b')).toHaveText(p.predicted_class);
      await expect(row.locator('strong')).toHaveText(
        (100 * p.class_probabilities[p.predicted_class]).toFixed(1) + '%',
      );
    }
    await button(page, '下一处分歧').click();
  }
  await page.getByLabel('回放速度').selectOption('2');
  const slider = page.getByLabel('定位回放时间');
  await slider.fill('6.1');
  await expect(page.locator('.model-row')).toHaveCount(0);
  await button(page, '播放回放').click();
  await expect.poll(async () => Number(await slider.inputValue())).toBeGreaterThan(6.55);
  await button(page, '暂停回放').click();
  await expect(button(page, '播放回放')).toBeVisible();
  await button(page, '下一段').click();
  await expect(page.locator('.window-step')).toContainText('16 – 26 s');
  await page.getByLabel('记录', { exact: true }).selectOption('119');
  await button(page, '上一段').click();
  await expect(button(page, '本段无分歧')).toBeDisabled();
  await page.getByLabel('导联', { exact: true }).selectOption({ index: 1 });
  await expect(page.locator('.compare p')).toContainText('MLII');
  await expect(page.locator('.model-row')).toHaveCount(0);
});

test('recover a failed request, keep mobile layouts and reduced motion usable', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route('**/api/ecg/playback/segment?*', (r) => r.abort(), { times: 1 });
  await page.goto('/');
  await button(page, '重新加载').click();
  await expect(page.locator('.home-player')).toBeVisible();
  await expect(page.locator('.pulse-switch')).toHaveCount(0);
  for (const path of ['/', '/analysis', '/replay']) {
    await segment(page, path);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    expect(await page.locator('.transport').evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(
      true,
    );
  }
  await button(page, '二分类').click();
  await expect(button(page, '二分类')).toHaveAttribute('aria-pressed', 'true');
});

test('existing workspace and dashboard stay accessible', async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem('ecg_ai_welcome_v1', JSON.stringify({ version: 1, completed: true })),
  );
  await segment(page, '/analysis');
  await page.getByText('完整工作台', { exact: true }).click();
  await expect(page.locator('.waveform-chart').first()).toBeVisible();
  await page.getByRole('link', { name: '项目总览', exact: true }).click();
  await expect(page.locator('.fidelity-dashboard')).toBeVisible();
  await page.getByRole('link', { name: '交互首页', exact: true }).click();
  await expect(page.locator('.home-player')).toBeVisible();
});
