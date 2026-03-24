import { http, HttpResponse } from "msw";

export const authHandlers = [
  http.post("/api/v1/auth/login", async ({ request }) => {
    const body = (await request.json()) as { username: string; password: string };
    if (body.username === "admin" && body.password === "admin123") {
      return HttpResponse.json({
        access_token: "mock-jwt-token",
        token_type: "bearer",
        username: "admin",
        role: "admin",
      });
    }
    return HttpResponse.json({ detail: "Invalid credentials" }, { status: 401 });
  }),

  http.post("/api/v1/auth/refresh", () => {
    return HttpResponse.json({ access_token: "refreshed-mock-token" });
  }),

  http.post("/api/v1/auth/logout", () => {
    return HttpResponse.json({ message: "Logged out" });
  }),
];
