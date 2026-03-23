import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ChatPanel } from "@/components/layout/ChatPanel";
import { useUIStore } from "@/stores/ui.store";
import { useChatStore } from "@/stores/chat.store";

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn().mockResolvedValue({ data: {} }),
    get: vi.fn().mockResolvedValue({ data: {} }),
  },
}));

// Mock dashboard summary hook
vi.mock("@/hooks/queries/useDashboard", () => ({
  useDashboardSummary: vi.fn().mockReturnValue({
    data: undefined,
    isLoading: false,
  }),
}));

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ChatPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("ChatPanel", () => {
  beforeEach(() => {
    useUIStore.setState({ chatPanelOpen: true });
    useChatStore.setState({
      messages: [],
      conversationId: null,
      isLoading: false,
      pendingConfirmation: null,
      error: null,
    });
  });

  it("renders when chatPanelOpen is true", () => {
    renderPanel();
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
  });

  it("does not render when chatPanelOpen is false", () => {
    useUIStore.setState({ chatPanelOpen: false });
    renderPanel();
    expect(screen.queryByTestId("chat-panel")).not.toBeInTheDocument();
  });

  it("shows AI Assistant header", () => {
    renderPanel();
    expect(screen.getByText("AI Assistant")).toBeInTheDocument();
  });

  it("contains chat messages area", () => {
    renderPanel();
    expect(screen.getByTestId("chat-messages")).toBeInTheDocument();
  });

  it("contains chat input", () => {
    renderPanel();
    expect(screen.getByTestId("chat-input")).toBeInTheDocument();
  });

  it("closes panel when X button is clicked", () => {
    renderPanel();
    const closeBtn = screen.getByTestId("chat-close-btn");
    fireEvent.click(closeBtn);
    expect(useUIStore.getState().chatPanelOpen).toBe(false);
  });

  it("does not show clear button when no messages exist", () => {
    renderPanel();
    expect(screen.queryByTestId("chat-clear-btn")).not.toBeInTheDocument();
  });

  it("shows clear button when messages exist", () => {
    useChatStore.getState().addMessage({
      id: "msg1",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
      timestamp: new Date().toISOString(),
    });

    renderPanel();
    expect(screen.getByTestId("chat-clear-btn")).toBeInTheDocument();
  });

  it("clears messages when clear button is clicked", () => {
    useChatStore.getState().addMessage({
      id: "msg1",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
      timestamp: new Date().toISOString(),
    });

    renderPanel();
    const clearBtn = screen.getByTestId("chat-clear-btn");
    fireEvent.click(clearBtn);
    expect(useChatStore.getState().messages).toHaveLength(0);
  });

  it("displays error message when error exists", () => {
    useChatStore.setState({ error: "Network error" });
    renderPanel();
    expect(screen.getByTestId("chat-error")).toBeInTheDocument();
    expect(screen.getByText("Network error")).toBeInTheDocument();
  });

  it("does not display error when error is null", () => {
    renderPanel();
    expect(screen.queryByTestId("chat-error")).not.toBeInTheDocument();
  });
});
