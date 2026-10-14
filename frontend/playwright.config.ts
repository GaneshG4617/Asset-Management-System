import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  outputDir: process.env.TEMP ? `${process.env.TEMP}/ams-playwright` : './e2e-output',
  use: {
    baseURL: 'http://127.0.0.1:8765',
    trace: 'off',
  },
});
