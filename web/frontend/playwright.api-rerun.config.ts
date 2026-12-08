import {defineConfig} from '@playwright/test';
import path from 'node:path';
import base from './playwright.agent-v3.config';
const root=path.resolve(__dirname,'../..');
const runId=process.env.ECG_API_RERUN_ID;
if(!runId || !/^[a-zA-Z0-9_-]+$/.test(runId)) throw new Error('Set ECG_API_RERUN_ID to an existing independent run');
export default defineConfig({...base,
 reporter:[['list'],['json',{outputFile:path.join(root,'results/rl_agent/llm_v3/api_comparisons',runId,'browser.json')}]],
 outputDir:path.join(root,'results/rl_agent/llm_v3/api_comparisons',runId,'browser-artifacts')});

