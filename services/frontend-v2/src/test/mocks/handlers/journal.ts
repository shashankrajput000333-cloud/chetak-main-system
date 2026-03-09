import { http, HttpResponse } from "msw";
import { mockJournalEntries } from "../data/journal";

export const journalHandlers = [
  http.get("/api/v1/journal", () => {
    return HttpResponse.json(mockJournalEntries);
  }),

  http.get("/api/v1/journal/:id", ({ params }) => {
    const entry = mockJournalEntries.find((e) => e.id === Number(params.id));
    if (!entry) {
      return HttpResponse.json({ detail: "Not found" }, { status: 404 });
    }
    return HttpResponse.json(entry);
  }),

  http.post("/api/v1/journal", async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({
      id: 99,
      user_id: 1,
      order_id: null,
      strategy_id: null,
      title: body.title ?? "New Entry",
      body: body.body ?? "",
      tags: body.tags ?? [],
      sentiment: body.sentiment ?? "neutral",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });
  }),

  http.patch("/api/v1/journal/:id", () => {
    return HttpResponse.json(mockJournalEntries[0]);
  }),

  http.delete("/api/v1/journal/:id", () => {
    return new HttpResponse(null, { status: 204 });
  }),
];
