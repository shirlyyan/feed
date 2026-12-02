import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // 开发期同源代理，前端代码里统一用相对路径
      "/api": "http://localhost:8000",
      "/media": "http://localhost:8000",
    },
  },
});
