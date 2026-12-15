import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: 1,
  use: {
    // localhost (pas 127.0.0.1) : le cookie httpOnly Lax de l'API est scope au host "localhost".
    baseURL: process.env.E2E_BASE_URL || "http://localhost:3000",
  },
});
