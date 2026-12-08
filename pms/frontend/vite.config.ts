import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    // 开发时把 /api 转给本机后端
    proxy: { "/api": process.env.PMS_API_TARGET ?? "http://127.0.0.1:8000" },
  },
});
