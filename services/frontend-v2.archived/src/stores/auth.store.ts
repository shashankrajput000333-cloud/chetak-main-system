import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AuthState {
  token: string;
  username: string;
  role: string;
  isAuthenticated: boolean;
  login: (token: string, username: string, role: string) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: "",
      username: "",
      role: "",
      isAuthenticated: false,
      login: (token, username, role) =>
        set({ token, username, role, isAuthenticated: true }),
      logout: () =>
        set({ token: "", username: "", role: "", isAuthenticated: false }),
    }),
    {
      name: "chetak-v2-auth",
      partialize: (state) => ({
        token: state.token,
        username: state.username,
        role: state.role,
        isAuthenticated: state.isAuthenticated,
      }),
    }
  )
);
