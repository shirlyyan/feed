import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 本机 8000 可能被其他项目占用，可用环境变量覆盖
const apiTarget = process.env.VITE_API_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // 开发期同源代理，前端代码里统一用相对路径
      "/api": apiTarget,
      "/media": apiTarget,
    },
  },
});
