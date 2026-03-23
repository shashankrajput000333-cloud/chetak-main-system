/**
 * Tests for authStore.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { useAuthStore } from "./authStore";

describe("authStore", () => {
  beforeEach(() => {
    // Reset store state before each test
    useAuthStore.setState({
      token: null,
      username: null,
      role: "viewer",
      isAuthenticated: false,
    });
    localStorage.clear();
    vi.clearAllMocks();
  });

  describe("initial state", () => {
    it("should have default unauthenticated state", () => {
      const state = useAuthStore.getState();
      expect(state.token).toBeNull();
      expect(state.username).toBeNull();
      expect(state.role).toBe("viewer");
      expect(state.isAuthenticated).toBe(false);
    });
  });

  describe("login", () => {
    it("should set token, username, and role on login", () => {
      const { login } = useAuthStore.getState();

      login("test-token-123", "testuser", "trader");

      const state = useAuthStore.getState();
      expect(state.token).toBe("test-token-123");
      expect(state.username).toBe("testuser");
      expect(state.role).toBe("trader");
      expect(state.isAuthenticated).toBe(true);
    });

    it("should persist credentials to localStorage", () => {
      const { login } = useAuthStore.getState();

      login("test-token-456", "adminuser", "admin");

      expect(localStorage.setItem).toHaveBeenCalledWith(
        "chetak_token",
        "test-token-456"
      );
      expect(localStorage.setItem).toHaveBeenCalledWith(
        "chetak_username",
        "adminuser"
      );
      expect(localStorage.setItem).toHaveBeenCalledWith("chetak_role", "admin");
    });

    it("should default role to viewer if not provided", () => {
      const { login } = useAuthStore.getState();

      login("token", "user");

      const state = useAuthStore.getState();
      expect(state.role).toBe("viewer");
    });

    it("should update existing session on re-login", () => {
      const { login } = useAuthStore.getState();

      login("token-1", "user1", "viewer");
      login("token-2", "user2", "admin");

      const state = useAuthStore.getState();
      expect(state.token).toBe("token-2");
      expect(state.username).toBe("user2");
      expect(state.role).toBe("admin");
    });
  });

  describe("logout", () => {
    it("should clear all auth state on logout", () => {
      const { login, logout } = useAuthStore.getState();

      login("test-token", "testuser", "trader");
      logout();

      const state = useAuthStore.getState();
      expect(state.token).toBeNull();
      expect(state.username).toBeNull();
      expect(state.role).toBe("viewer");
      expect(state.isAuthenticated).toBe(false);
    });

    it("should remove credentials from localStorage", () => {
      const { login, logout } = useAuthStore.getState();

      login("test-token", "testuser", "trader");
      logout();

      expect(localStorage.removeItem).toHaveBeenCalledWith("chetak_token");
      expect(localStorage.removeItem).toHaveBeenCalledWith("chetak_username");
      expect(localStorage.removeItem).toHaveBeenCalledWith("chetak_role");
    });

    it("should be safe to call logout when not authenticated", () => {
      const { logout } = useAuthStore.getState();

      expect(() => logout()).not.toThrow();

      const state = useAuthStore.getState();
      expect(state.isAuthenticated).toBe(false);
    });
  });

  describe("role-based access", () => {
    it("should store admin role correctly", () => {
      const { login } = useAuthStore.getState();
      login("token", "admin", "admin");
      expect(useAuthStore.getState().role).toBe("admin");
    });

    it("should store trader role correctly", () => {
      const { login } = useAuthStore.getState();
      login("token", "trader", "trader");
      expect(useAuthStore.getState().role).toBe("trader");
    });

    it("should store viewer role correctly", () => {
      const { login } = useAuthStore.getState();
      login("token", "viewer", "viewer");
      expect(useAuthStore.getState().role).toBe("viewer");
    });
  });
});
