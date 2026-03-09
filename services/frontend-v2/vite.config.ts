import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
    server: {
      port: 5174,
      proxy: {
        "/api": {
          target: env.VITE_PROXY_TARGET || "http://localhost:8000",
          changeOrigin: true,
        },
        "/ws": {
          target: env.VITE_WS_PROXY_TARGET || "ws://localhost:8000",
          ws: true,
        },
      },
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes("node_modules/react-dom") || id.includes("node_modules/react/")) return "vendor-react";
            if (id.includes("node_modules/zustand") || id.includes("node_modules/@tanstack/react-query")) return "vendor-state";
            if (id.includes("node_modules/axios")) return "vendor-network";
            if (id.includes("node_modules/lucide-react")) return "vendor-icons";
            if (id.includes("node_modules/recharts") || id.includes("node_modules/d3-")) return "vendor-charts-recharts";
            if (id.includes("node_modules/ag-grid-")) return "vendor-ag-grid";
            if (id.includes("node_modules/lightweight-charts")) return "vendor-charts-lw";
          },
        },
      },
      chunkSizeWarningLimit: 1000,
      sourcemap: "hidden",
    },
  };
});
