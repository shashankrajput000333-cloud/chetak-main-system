import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent, waitFor } from "@/test/test-utils";
import { NLStrategyInput } from "../NLStrategyInput";
import { useBuilderStore } from "../useBuilderStore";

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

import api from "@/api/client";
const mockPost = vi.mocked(api.post);

describe("NLStrategyInput", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useBuilderStore.getState().reset();
  });

  it("renders textarea with placeholder", () => {
    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    expect(textarea).toBeInTheDocument();
    expect(textarea).toHaveAttribute("placeholder");
  });

  it("renders submit button", () => {
    renderWithProviders(<NLStrategyInput />);
    expect(screen.getByTestId("nl-submit-btn")).toBeInTheDocument();
  });

  it("disables submit when textarea is empty", () => {
    renderWithProviders(<NLStrategyInput />);
    expect(screen.getByTestId("nl-submit-btn")).toBeDisabled();
  });

  it("enables submit when text is entered", () => {
    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "Buy when RSI below 30" } });
    expect(screen.getByTestId("nl-submit-btn")).not.toBeDisabled();
  });

  it("shows clear button when text is entered", () => {
    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "test" } });
    expect(screen.getByTestId("nl-clear-btn")).toBeInTheDocument();
  });

  it("clears text on clear button click", () => {
    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "some text" } });
    fireEvent.click(screen.getByTestId("nl-clear-btn"));
    expect(textarea.value).toBe("");
  });

  it("submits to API and parses response", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv_123",
        message: {
          parts: [
            {
              type: "tool_result",
              result: {
                type: "mean_reversion",
                name: "RSI Mean Reversion",
                params: { period: 14, threshold: 30 },
                indicators: ["RSI"],
                regime_affinity: { TRENDING_UP: 0.5, TRENDING_DOWN: 0.8 },
              },
            },
          ],
        },
      },
    });

    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "Buy when RSI below 30" } });
    fireEvent.click(screen.getByTestId("nl-submit-btn"));

    await waitFor(() => {
      expect(mockPost).toHaveBeenCalledTimes(1);
    });

    await waitFor(() => {
      const state = useBuilderStore.getState();
      expect(state.parsedStrategy).not.toBeNull();
      expect(state.parsedStrategy!.type).toBe("mean_reversion");
    });
  });

  it("shows loading state while parsing", async () => {
    // Never resolves
    mockPost.mockReturnValue(new Promise(() => {}));

    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "Test strategy" } });
    fireEvent.click(screen.getByTestId("nl-submit-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("nl-loading")).toBeInTheDocument();
    });
  });

  it("shows error when API call fails", async () => {
    mockPost.mockRejectedValueOnce(new Error("Network error"));

    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "Test strategy" } });
    fireEvent.click(screen.getByTestId("nl-submit-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("nl-error")).toBeInTheDocument();
    });
  });

  it("falls back to NL derivation when no tool_result", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv_456",
        message: {
          parts: [
            { type: "text", text: "I'll create a mean reversion strategy based on RSI..." },
          ],
        },
      },
    });

    renderWithProviders(<NLStrategyInput />);
    const textarea = screen.getByTestId("nl-textarea");
    fireEvent.change(textarea, { target: { value: "Buy when RSI drops below 30" } });
    fireEvent.click(screen.getByTestId("nl-submit-btn"));

    await waitFor(() => {
      const state = useBuilderStore.getState();
      expect(state.parsedStrategy).not.toBeNull();
      expect(state.parsedStrategy!.indicators).toContain("RSI");
    });
  });
});
