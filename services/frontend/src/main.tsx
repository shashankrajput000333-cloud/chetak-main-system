import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";
import { router } from "./router";
import { AUTH_DISABLED, API_BASE_URL } from "./config";
import { useAuthStore } from "./stores/auth.store";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

// Auto-login when DISABLE_AUTH=true (development/Docker mode)
async function autoLogin() {
  if (!AUTH_DISABLED) return;
  const baseUrl = API_BASE_URL.replace("/api/v1", "");
  try {
    const res = await fetch(`${baseUrl}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: "admin", password: "admin123" }),
    });
    if (res.ok) {
      const data = await res.json();
      useAuthStore.getState().login(data.access_token, "admin", data.role || "admin");
      console.info("[visor] Auto-login successful (DISABLE_AUTH=true)");
    }
  } catch {
    console.warn("[visor] Auto-login failed — backend may not be running");
  }
}

autoLogin().then(() => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>
  );
});
