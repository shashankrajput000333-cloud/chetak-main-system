import { describe, it, expect, beforeEach } from "vitest";
import { useAuthStore } from "./auth.store";

describe("AuthStore", () => {
  beforeEach(() => {
    useAuthStore.setState({
      token: "",
      username: "",
      role: "",
      isAuthenticated: false,
    });
  });

  it("should start unauthenticated", () => {
    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(false);
    expect(state.token).toBe("");
  });

  it("should login and set auth state", () => {
    useAuthStore.getState().login("jwt-token", "admin", "admin");
    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(true);
    expect(state.token).toBe("jwt-token");
    expect(state.username).toBe("admin");
    expect(state.role).toBe("admin");
  });

  it("should logout and clear auth state", () => {
    useAuthStore.getState().login("jwt-token", "admin", "admin");
    useAuthStore.getState().logout();
    const state = useAuthStore.getState();
    expect(state.isAuthenticated).toBe(false);
    expect(state.token).toBe("");
    expect(state.username).toBe("");
  });
});
