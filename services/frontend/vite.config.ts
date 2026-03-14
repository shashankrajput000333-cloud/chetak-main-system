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
      port: 5173,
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
          manualChunks: {
            "vendor-react": ["react", "react-dom", "react-router-dom"],
            "vendor-state": ["zustand", "@tanstack/react-query"],
            "vendor-network": ["axios"],
            "vendor-icons": ["lucide-react"],
            "vendor-charts-lw": ["lightweight-charts"],
            "vendor-charts-recharts": ["recharts"],
            "vendor-ui": [
              "@radix-ui/react-dialog",
              "@radix-ui/react-dropdown-menu",
              "@radix-ui/react-tabs",
              "@radix-ui/react-tooltip",
              "@radix-ui/react-popover",
              "@radix-ui/react-select",
            ],
            "vendor-nivo": ["@nivo/heatmap"],
            "vendor-speedometer": ["react-d3-speedometer"],
          },
        },
      },
      chunkSizeWarningLimit: 250,
      sourcemap: "hidden",
    },
  };
});
