import { create } from "zustand";

const TOKEN_KEY = "chetak_token";
const USERNAME_KEY = "chetak_username";
const ROLE_KEY = "chetak_role";
export type UserRole = "admin" | "trader" | "viewer";

interface AuthState {
  token: string | null;
  username: string | null;
  role: UserRole;
  isAuthenticated: boolean;
  login: (token: string, username: string, role?: UserRole) => void;
  logout: () => void;
}

// Read initial state from localStorage
const getInitialToken = (): string | null => {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
};

const getInitialUsername = (): string | null => {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(USERNAME_KEY);
};

const getInitialRole = (): UserRole => {
  if (typeof window === "undefined") return "viewer";
  const role = localStorage.getItem(ROLE_KEY);
  if (role === "admin" || role === "trader" || role === "viewer") {
    return role;
  }
  return "viewer";
};

export const useAuthStore = create<AuthState>((set) => ({
  token: getInitialToken(),
  username: getInitialUsername(),
  role: getInitialRole(),
  isAuthenticated: Boolean(getInitialToken()),

  login: (token: string, username: string, role: UserRole = "viewer") => {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USERNAME_KEY, username);
    localStorage.setItem(ROLE_KEY, role);
    set({ token, username, role, isAuthenticated: true });
  },

  logout: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USERNAME_KEY);
    localStorage.removeItem(ROLE_KEY);
    set({ token: null, username: null, role: "viewer", isAuthenticated: false });
  },
}));
