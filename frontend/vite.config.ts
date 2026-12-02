/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the browser talks to one origin; Vite forwards /svc/<service>/api/...
// to each backend service. Only public /api/ routes are proxied — never /internal/.
const services: Record<string, number> = {
  identity: 8001,
  catalog: 8002,
  quote: 8003,
  application: 8004,
  underwriting: 8005,
  payment: 8006,
  policy: 8007,
  claims: 8008,
  knowledge: 8009,
};

const host = process.env.SERVICES_HOST ?? "127.0.0.1";

const proxy = Object.fromEntries(
  Object.entries(services).map(([name, port]) => [
    `/svc/${name}/api/`,
    {
      target: `http://${host}:${port}`,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(`/svc/${name}`, ""),
    },
  ]),
);

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});
