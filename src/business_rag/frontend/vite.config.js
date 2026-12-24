import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` works like nginx does in Docker: /api/... is passed to the backend on :3000
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:3000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
