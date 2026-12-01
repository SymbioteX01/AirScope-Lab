import { existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..");
const venvPythonWin = path.join(repoRoot, "backend", ".venv", "Scripts", "python.exe");
const venvPythonPosix = path.join(repoRoot, "backend", ".venv", "bin", "python");
const pythonBin = existsSync(venvPythonWin)
  ? venvPythonWin
  : existsSync(venvPythonPosix)
    ? venvPythonPosix
    : "python";

const mockBackendScript = path.join(repoRoot, "tests", "e2e", "mock_backend.py");
const e2eStateDir = path.join(os.tmpdir(), "airscope-lab-playwright-state");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 45_000,
  expect: {
    timeout: 10_000,
  },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command: `"${pythonBin}" "${mockBackendScript}" --port 8000 --state-dir "${e2eStateDir}"`,
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: "npm run preview -- --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
