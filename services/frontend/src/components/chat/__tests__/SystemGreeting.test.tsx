import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SystemGreeting } from "../SystemGreeting";
import { useChatStore } from "@/stores/chat.store";

// Mock the useDashboardSummary hook
vi.mock("@/hooks/queries/useDashboard", () => ({
  useDashboardSummary: vi.fn(),
}));

import { useDashboardSummary } from "@/hooks/queries/useDashboard";
const mockUseDashboardSummary = useDashboardSummary as ReturnType<typeof vi.fn>;

function renderGreeting() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SystemGreeting />
    </QueryClientProvider>,
  );
}

describe("SystemGreeting", () => {
  beforeEach(() => {
    useChatStore.setState({
      messages: [],
      conversationId: null,
      isLoading: false,
      pendingConfirmation: null,
      error: null,
    });
  });

  it("shows loading skeleton when data is loading and no messages", () => {
    mockUseDashboardSummary.mockReturnValue({
      data: undefined,
      isLoading: true,
    });
    renderGreeting();
    expect(screen.getByTestId("greeting-loading")).toBeInTheDocument();
  });

  it("adds greeting message when summary loads", async () => {
    mockUseDashboardSummary.mockReturnValue({
      data: {
        active_strategies: 5,
        total_strategies: 10,
        net_pnl: 234,
        positions: 3,
        kill_switch_active: false,
      },
      isLoading: false,
    });

    renderGreeting();

    await waitFor(() => {
      const messages = useChatStore.getState().messages;
      expect(messages.length).toBe(1);
      expect(messages[0].role).toBe("assistant");
      expect(messages[0].id).toBe("system_greeting");
    });
  });

  it("includes P&L in greeting when non-zero", async () => {
    mockUseDashboardSummary.mockReturnValue({
      data: {
        active_strategies: 5,
        total_strategies: 10,
        net_pnl: 1234,
        positions: 2,
        kill_switch_active: false,
      },
      isLoading: false,
    });

    renderGreeting();

    await waitFor(() => {
      const messages = useChatStore.getState().messages;
      const text = messages[0]?.parts[0];
      expect(text).toBeDefined();
      if (text?.type === "text") {
        expect(text.text).toContain("P&L");
      }
    });
  });

  it("mentions kill switch when active", async () => {
    mockUseDashboardSummary.mockReturnValue({
      data: {
        active_strategies: 0,
        total_strategies: 10,
        net_pnl: 0,
        positions: 0,
        kill_switch_active: true,
      },
      isLoading: false,
    });

    renderGreeting();

    await waitFor(() => {
      const messages = useChatStore.getState().messages;
      const text = messages[0]?.parts[0];
      if (text?.type === "text") {
        expect(text.text).toContain("Kill switch is ACTIVE");
      }
    });
  });

  it("does not add greeting twice if messages already exist", () => {
    useChatStore.setState({
      messages: [
        {
          id: "existing",
          role: "user",
          parts: [{ type: "text", text: "hello" }],
          timestamp: new Date().toISOString(),
        },
      ],
    });

    mockUseDashboardSummary.mockReturnValue({
      data: {
        active_strategies: 5,
        total_strategies: 10,
        net_pnl: 0,
        positions: 0,
        kill_switch_active: false,
      },
      isLoading: false,
    });

    renderGreeting();

    // Should still have just the 1 existing message
    const messages = useChatStore.getState().messages;
    expect(messages.length).toBe(1);
    expect(messages[0].id).toBe("existing");
  });

  it("does not show loading skeleton if messages already exist", () => {
    useChatStore.setState({
      messages: [
        {
          id: "existing",
          role: "assistant",
          parts: [{ type: "text", text: "greeting" }],
          timestamp: new Date().toISOString(),
        },
      ],
    });

    mockUseDashboardSummary.mockReturnValue({
      data: undefined,
      isLoading: true,
    });

    renderGreeting();
    expect(screen.queryByTestId("greeting-loading")).not.toBeInTheDocument();
  });

  it("renders null after greeting is added", async () => {
    mockUseDashboardSummary.mockReturnValue({
      data: {
        active_strategies: 3,
        total_strategies: 5,
        net_pnl: 0,
        positions: 0,
        kill_switch_active: false,
      },
      isLoading: false,
    });

    const { container } = renderGreeting();

    await waitFor(() => {
      expect(useChatStore.getState().messages.length).toBe(1);
    });

    // After greeting is added, component returns null (not the skeleton)
    expect(screen.queryByTestId("greeting-loading")).not.toBeInTheDocument();
  });
});
