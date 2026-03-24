import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";

// Mock sub-components
vi.mock("./components/journal-entry-card", () => ({
  JournalEntryCard: ({ entry }: { entry: { title: string } }) => (
    <div data-testid="journal-card">{entry.title}</div>
  ),
}));
vi.mock("./components/journal-form", () => ({
  JournalForm: () => null,
}));

import JournalPage from "./journal-page";

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("JournalPage", () => {
  it("renders page title and New Entry button", () => {
    renderWithProviders(<JournalPage />);
    expect(screen.getByText("Trade Journal")).toBeInTheDocument();
    expect(screen.getByText("New Entry")).toBeInTheDocument();
  });

  it("has a search input", () => {
    renderWithProviders(<JournalPage />);
    expect(screen.getByPlaceholderText("Search by title or body...")).toBeInTheDocument();
  });

  it("renders journal entries after data loads", async () => {
    renderWithProviders(<JournalPage />);
    await waitFor(() => {
      expect(screen.getAllByTestId("journal-card")).toHaveLength(3);
    });
  });

  it("shows entry titles from API", async () => {
    renderWithProviders(<JournalPage />);
    await waitFor(() => {
      expect(screen.getByText("EMA Crossover strong signal on RELIANCE")).toBeInTheDocument();
      expect(screen.getByText("RSI oversold but weak bounce")).toBeInTheDocument();
      expect(screen.getByText("Market regime shift to ranging")).toBeInTheDocument();
    });
  });

  it("displays entry count badge", async () => {
    renderWithProviders(<JournalPage />);
    await waitFor(() => {
      expect(screen.getByText("3")).toBeInTheDocument();
    });
  });
});
