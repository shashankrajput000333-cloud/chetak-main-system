import api from "@/api/client";
import type { LoginRequest, LoginResponse } from "@/types/api";

export const authApi = {
  login: (data: LoginRequest) => api.post<LoginResponse>("/auth/login", data),
  logout: () => api.post("/auth/logout"),
  refresh: () => api.post<{ access_token: string }>("/auth/refresh"),
  verifyPin: (pin: string) => api.post("/auth/verify-pin", { pin }),
};
