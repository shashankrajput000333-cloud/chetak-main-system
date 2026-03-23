import { create } from "zustand";

interface AuthState {
  token: string;
  username: string;
  role: string;
  isAuthenticated: boolean;
  login: (token: string, username: string, role: string) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: "",
  username: "",
  role: "",
  isAuthenticated: false,
  login: (token, username, role) =>
    set({ token, username, role, isAuthenticated: true }),
  logout: () =>
    set({ token: "", username: "", role: "", isAuthenticated: false }),
}));
