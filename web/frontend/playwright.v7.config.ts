import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';
const root=path.resolve(__dirname,'../..');
process.env.ECG_REVALIDATION_SHOTS=path.join(root,'results/rl_agent/validation/screenshots/v6');
process.env.ECG_HUNTER_DATABASE=path.join(root,'results/rl_agent/validation/hunter.sqlite3');
export default defineConfig({
 testDir:'./tests',testMatch:['v7-agent.spec.ts','rhythm-lab.spec.ts','rhythm-hunter-regression.spec.ts','round2-routes.spec.ts'],workers:1,retries:0,timeout:90000,expect:{timeout:20000},
 reporter:[['list'],['json',{outputFile:path.join(root,'results/rl_agent/validation/browser.json')}]],
 outputDir:path.join(root,'results/rl_agent/validation/browser-artifacts'),
 use:{baseURL:'http://127.0.0.1:8157',channel:'chrome',...devices['Desktop Chrome'],viewport:{width:1720,height:1050},trace:'retain-on-failure'},
 webServer:{command:'.venv\\Scripts\\python.exe -B -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8157 --log-level warning',cwd:root,url:'http://127.0.0.1:8157/api/health',timeout:180000,reuseExistingServer:false,
 env:{ECG_LOG_LEVEL:'WARNING',ECG_HUNTER_DATABASE:process.env.ECG_HUNTER_DATABASE,OMP_NUM_THREADS:'2',MKL_NUM_THREADS:'2'}},
});

