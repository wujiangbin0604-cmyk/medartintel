import { defineConfig } from '@playwright/test';
import config from './playwright.submission.config';
export default defineConfig({...config, testMatch:'submission.spec.ts', use:{...config.use,baseURL:'http://127.0.0.1:8138'},webServer:{...(config.webServer as any),command:'python -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8138 --log-level warning',url:'http://127.0.0.1:8138/api/health'}});
