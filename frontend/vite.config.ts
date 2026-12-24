import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The dashboard talks to the FastAPI backend through a dev proxy, so no CORS
// configuration is required on the API and no backend URL is hardcoded in the bundle.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const apiTarget = env.VITE_API_PROXY_TARGET || "http://127.0.0.1:8000";
  const proxy = {
    "/api": { target: apiTarget, changeOrigin: true },
    "/docs": { target: apiTarget, changeOrigin: true },
    "/openapi.json": { target: apiTarget, changeOrigin: true },
  };

  return {
    plugins: [react()],
    server: { host: "127.0.0.1", port: 5173, proxy },
    preview: { host: "127.0.0.1", port: 4173, proxy },
  };
});
