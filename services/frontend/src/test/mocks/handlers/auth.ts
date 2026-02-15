/**
 * MSW handlers for authentication API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

// Mock user database
const mockUsers = new Map([
  ["admin", { password: "admin123", role: "admin" as const }],
  ["trader", { password: "trader123", role: "trader" as const }],
  ["viewer", { password: "viewer123", role: "viewer" as const }],
]);

// Active tokens
const activeTokens = new Set<string>();

export const authHandlers = [
  // POST /auth/login
  http.post(`${API_BASE}/auth/login`, async ({ request }) => {
    await delay(50);
    const body = (await request.json()) as { username: string; password: string };
    const user = mockUsers.get(body.username);

    if (!user || user.password !== body.password) {
      return HttpResponse.json(
        { detail: "Invalid credentials" },
        { status: 401 }
      );
    }

    const token = `mock-token-${body.username}-${Date.now()}`;
    activeTokens.add(token);

    return HttpResponse.json({
      access_token: token,
      token_type: "bearer",
      role: user.role,
    });
  }),

  // POST /auth/register
  http.post(`${API_BASE}/auth/register`, async ({ request }) => {
    await delay(50);
    const body = (await request.json()) as {
      username: string;
      email: string;
      password: string;
    };

    if (mockUsers.has(body.username)) {
      return HttpResponse.json(
        { detail: "Username already exists" },
        { status: 400 }
      );
    }

    return HttpResponse.json(
      { message: "User registered successfully" },
      { status: 201 }
    );
  }),

  // POST /auth/refresh
  http.post(`${API_BASE}/auth/refresh`, async ({ request }) => {
    await delay(50);
    const authHeader = request.headers.get("Authorization");
    const token = authHeader?.replace("Bearer ", "");

    if (!token || !activeTokens.has(token)) {
      return HttpResponse.json(
        { detail: "Invalid or expired token" },
        { status: 401 }
      );
    }

    // Generate new token
    const newToken = `mock-token-refreshed-${Date.now()}`;
    activeTokens.delete(token);
    activeTokens.add(newToken);

    return HttpResponse.json({
      access_token: newToken,
      token_type: "bearer",
    });
  }),

  // POST /auth/logout
  http.post(`${API_BASE}/auth/logout`, async ({ request }) => {
    await delay(50);
    const authHeader = request.headers.get("Authorization");
    const token = authHeader?.replace("Bearer ", "");

    if (token) {
      activeTokens.delete(token);
    }

    return HttpResponse.json({ message: "Logged out successfully" });
  }),

  // GET /auth/me
  http.get(`${API_BASE}/auth/me`, async ({ request }) => {
    await delay(50);
    const authHeader = request.headers.get("Authorization");
    const token = authHeader?.replace("Bearer ", "");

    if (!token || !activeTokens.has(token)) {
      return HttpResponse.json(
        { detail: "Not authenticated" },
        { status: 401 }
      );
    }

    // Extract username from token
    const match = token.match(/mock-token-(?:refreshed-)?(\w+)/);
    const username = match?.[1] || "unknown";
    const user = mockUsers.get(username);

    return HttpResponse.json({
      username,
      role: user?.role || "viewer",
    });
  }),
];

// Helper to add a token for testing
export const addMockToken = (token: string): void => {
  activeTokens.add(token);
};

// Helper to clear all tokens
export const clearMockTokens = (): void => {
  activeTokens.clear();
};
