import axios from "axios";
import { useAuthStore } from "@/stores/auth.store";
import { API_BASE_URL } from "@/config";

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

// Request interceptor: attach JWT + CSRF + trailing slash
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const csrfMatch = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
  if (csrfMatch) {
    config.headers["X-CSRF-Token"] = decodeURIComponent(csrfMatch[1]);
  }
  config.headers["X-Requested-With"] = "XMLHttpRequest";

  // Ensure trailing slash on all paths — FastAPI redirect_slashes sends 307
  // to internal Docker hostname (forge:8000) which browser cannot reach.
  if (config.url) {
    const qIdx = config.url.indexOf("?");
    if (qIdx === -1) {
      if (!config.url.endsWith("/")) config.url += "/";
    } else {
      const path = config.url.slice(0, qIdx);
      if (!path.endsWith("/")) {
        config.url = path + "/" + config.url.slice(qIdx);
      }
    }
  }

  return config;
});

// Response interceptor: 401 -> refresh token -> retry
let isRefreshing = false;
let refreshQueue: Array<(token: string | null) => void> = [];

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config;
    const status = error?.response?.status as number | undefined;
    const isAuthRoute = String(originalRequest?.url ?? "").includes("/auth/");
    if (status === 401 && error?.response && originalRequest && !originalRequest._retry && !isAuthRoute) {
      originalRequest._retry = true;
      if (isRefreshing) {
        const token = await new Promise<string | null>((resolve) => {
          refreshQueue.push(resolve);
        });
        if (token) originalRequest.headers.Authorization = `Bearer ${token}`;
        return api(originalRequest);
      }
      isRefreshing = true;
      try {
        const refreshRes = await api.post<{ access_token: string }>("/auth/refresh");
        const token = refreshRes.data.access_token;
        const { username, role } = useAuthStore.getState();
        useAuthStore.getState().login(token, username, role);
        refreshQueue.forEach((resolve) => resolve(token));
        refreshQueue = [];
        originalRequest.headers.Authorization = `Bearer ${token}`;
        return api(originalRequest);
      } catch (refreshErr) {
        refreshQueue.forEach((resolve) => resolve(null));
        refreshQueue = [];
        useAuthStore.getState().logout();
        throw refreshErr;
      } finally {
        isRefreshing = false;
      }
    }
    throw error;
  }
);

export default api;
