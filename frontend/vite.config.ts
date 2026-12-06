import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev server. The API base is read at runtime from import.meta.env.VITE_API_BASE (src/shared/api.ts).
// In dev we set VITE_API_BASE="" so the SPA calls the API SAME-ORIGIN (/api/...) and Vite proxies it
// to the backend — mirroring production (Caddy serves the SPA and proxies /api on one origin). Same
// origin is what lets the HttpOnly refresh cookie (SameSite=Lax, host-only) work identically in dev
// and prod, instead of the cross-origin/cross-site cookie footguns of talking to :8000 directly.
// VITE_PROXY_TARGET is the backend: the compose service (http://api:8000) in Docker, localhost:8000
// for a bare `npm run dev` on the host.
const proxyTarget = process.env.VITE_PROXY_TARGET || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": { target: proxyTarget, changeOrigin: true },
      "/health": { target: proxyTarget, changeOrigin: true },
    },
  },
});
