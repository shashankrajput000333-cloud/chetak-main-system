/**
 * Tests for auth API endpoints.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { authApi } from "./auth";
import { server } from "@/test/mocks/server";
import { http, HttpResponse } from "msw";

describe("authApi", () => {
  describe("login", () => {
    it("should login with valid credentials", async () => {
      const result = await authApi.login({
        username: "admin",
        password: "admin123",
      });

      expect(result.access_token).toBeDefined();
      expect(result.token_type).toBe("bearer");
      expect(result.role).toBe("admin");
    });

    it("should throw on invalid credentials", async () => {
      await expect(
        authApi.login({ username: "invalid", password: "wrong" })
      ).rejects.toThrow();
    });

    it("should parse response with Zod schema", async () => {
      const result = await authApi.login({
        username: "trader",
        password: "trader123",
      });

      expect(typeof result.access_token).toBe("string");
      expect(result.access_token.length).toBeGreaterThan(0);
    });
  });

  describe("register", () => {
    it("should register new user", async () => {
      // Override handler for this test
      server.use(
        http.post("/api/v1/auth/register", () => {
          return HttpResponse.json({
            access_token: "new-user-token",
            token_type: "bearer",
            role: "viewer",
          }, { status: 201 });
        })
      );

      const result = await authApi.register({
        username: "newuser",
        email: "new@test.com",
        password: "securepass123",
      });

      expect(result.access_token).toBeDefined();
    });

    it("should reject duplicate username", async () => {
      server.use(
        http.post("/api/v1/auth/register", () => {
          return HttpResponse.json(
            { detail: "Username already exists" },
            { status: 400 }
          );
        })
      );

      await expect(
        authApi.register({
          username: "admin",
          email: "admin@test.com",
          password: "password123",
        })
      ).rejects.toThrow();
    });
  });

  describe("refresh", () => {
    it("should refresh token", async () => {
      server.use(
        http.post("/api/v1/auth/refresh", () => {
          return HttpResponse.json({
            access_token: "refreshed-token-123",
            token_type: "bearer",
          });
        })
      );

      const result = await authApi.refresh();

      expect(result.access_token).toBe("refreshed-token-123");
      expect(result.token_type).toBe("bearer");
    });

    it("should throw on invalid/expired refresh token", async () => {
      server.use(
        http.post("/api/v1/auth/refresh", () => {
          return HttpResponse.json(
            { detail: "Invalid refresh token" },
            { status: 401 }
          );
        })
      );

      await expect(authApi.refresh()).rejects.toThrow();
    });
  });

  describe("logout", () => {
    it("should logout successfully", async () => {
      server.use(
        http.post("/api/v1/auth/logout", () => {
          return HttpResponse.json({ message: "Logged out" });
        })
      );

      await expect(authApi.logout()).resolves.not.toThrow();
    });
  });

  describe("me", () => {
    it("should get current user info", async () => {
      server.use(
        http.get("/api/v1/auth/me", () => {
          return HttpResponse.json({
            username: "testuser",
            role: "trader",
          });
        })
      );

      const result = await authApi.me();

      expect(result.username).toBe("testuser");
      expect(result.role).toBe("trader");
    });

    it("should throw when not authenticated", async () => {
      server.use(
        http.get("/api/v1/auth/me", () => {
          return HttpResponse.json(
            { detail: "Not authenticated" },
            { status: 401 }
          );
        })
      );

      await expect(authApi.me()).rejects.toThrow();
    });
  });

  describe("verifyPin", () => {
    it("should verify valid PIN", async () => {
      server.use(
        http.post("/api/v1/auth/verify-pin", async ({ request }) => {
          const body = await request.json() as { pin: string };
          return HttpResponse.json({ valid: body.pin === "1234" });
        })
      );

      const result = await authApi.verifyPin("1234");
      expect(result.valid).toBe(true);
    });

    it("should reject invalid PIN", async () => {
      server.use(
        http.post("/api/v1/auth/verify-pin", () => {
          return HttpResponse.json({ valid: false });
        })
      );

      const result = await authApi.verifyPin("0000");
      expect(result.valid).toBe(false);
    });
  });
});
