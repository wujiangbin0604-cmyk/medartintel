import {test,expect} from '@playwright/test';
import path from 'node:path';
test('Agent V3 deterministic report, evidence facts and independent completion states',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('ecg_ai_welcome_v1',JSON.stringify({version:1,completed:true})));
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('/agent');await page.waitForLoadState('networkidle');
 await expect(page.getByRole('combobox',{name:'分析任务类型'})).toBeVisible();
 await page.getByRole('combobox',{name:'Agent策略'}).click();
 await page.getByTitle('fixed_fusion',{exact:true}).click();
 await page.getByRole('button',{name:'开始分析',exact:true}).click();
 await expect(page.getByRole('heading',{name:'工具证据摘要',exact:true})).toBeVisible();
 await expect(page.getByText('分类完成',{exact:true})).toBeVisible();
 await expect(page.getByText('报告完成',{exact:true})).toBeVisible();
 await expect(page.getByText('任务要求已满足',{exact:true})).toBeVisible();
 await expect(page.locator('.agent-comparison')).toContainText('current_rr_s');
 await page.screenshot({path:path.resolve(__dirname,'../../../results/rl_agent/llm_v3/screenshots/agent-report.png'),fullPage:true});
 expect(errors).toEqual([]);
});

