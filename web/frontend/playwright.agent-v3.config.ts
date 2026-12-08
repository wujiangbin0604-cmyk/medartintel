import {defineConfig} from '@playwright/test';
import path from 'node:path';
import base from './playwright.v7.config';
const root=path.resolve(__dirname,'../..');
export default defineConfig({
 ...base,
 testMatch:['v7-agent.spec.ts','round2-routes.spec.ts','agent-v3.spec.ts'],
 reporter:[['list'],['json',{outputFile:path.join(root,'results/rl_agent/llm_v3/browser.json')}]],
 outputDir:path.join(root,'results/rl_agent/llm_v3/browser-artifacts')
});

