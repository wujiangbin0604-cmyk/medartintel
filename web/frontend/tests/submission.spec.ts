import { test, expect } from '@playwright/test';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';

test('V7 preview, exact binary downloads and mobile layout', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.stack || e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('response', r => { if (r.status() >= 400) errors.push(String(r.status())); });
  await page.addInitScript(() => { if (window === window.top) localStorage.setItem('ecg_ai_welcome_v1', JSON.stringify({version:1,completed:true})); });
  await page.goto('/paper');
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('heading', {name: '心电智能分析中的节律融合与自主决策研究'})).toBeVisible();
  await expect(page.locator('iframe[title="论文预览"]')).toBeVisible();
  const digest = (file: string) => createHash('sha256').update(readFileSync(file)).digest('hex');
  for (const ext of ['pdf','docx','md']) {
    const waiting = page.waitForEvent('download');
    await page.getByText('下载 ' + ext.toUpperCase(), {exact: true}).click();
    const file = await waiting;
    const expected = 'ECG_AI_综合科研版V7_格式终稿.' + ext;
    expect(file.suggestedFilename()).toBe(expected);
    expect(digest(await file.path())).toBe(digest(path.resolve(__dirname, '../../../paper', ext==='md'?'draft':'final', expected)));
  }
  await page.screenshot({path:'../runtime/submission.png'});
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({path:'../runtime/submission-mobile.png'});
  expect(errors).toEqual([]);
});


