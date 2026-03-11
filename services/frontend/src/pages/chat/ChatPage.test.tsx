/**
 * Tests for ChatPage.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import ChatPage from "./ChatPage";

// Mock ScrollArea — Radix UI scroll primitives don't work in jsdom
vi.mock("@/components/ui/scroll-area", () => ({
  ScrollArea: ({ children, ...props }: { children: React.ReactNode }) => (
    <div data-testid="scroll-area" {...props}>{children}</div>
  ),
}));

// Mock Tooltip — Radix tooltips need pointer events not available in jsdom
vi.mock("@/components/ui/tooltip", () => ({
  Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  TooltipTrigger: ({ children }: { children: React.ReactNode; asChild?: boolean }) => <>{children}</>,
  TooltipContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  TooltipProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

describe("ChatPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<ChatPage />);
      expect(screen.getByText("AI Trading Assistant")).toBeInTheDocument();
    });

    it("should render the message input", () => {
      render(<ChatPage />);
      expect(screen.getByPlaceholderText("Ask anything about your portfolio...")).toBeInTheDocument();
    });

    it("should render provider selector text", () => {
      render(<ChatPage />);
      // Provider selector shows the selected value
      expect(screen.getByText("Claude (Recommended)")).toBeInTheDocument();
    });

    it("should render safety tiers indicator", () => {
      render(<ChatPage />);
      expect(screen.getByText("Safety tiers active")).toBeInTheDocument();
    });

    it("should render disclaimer text", () => {
      render(<ChatPage />);
      expect(screen.getByText(/AI responses may be inaccurate/i)).toBeInTheDocument();
    });
  });

  describe("system welcome message", () => {
    it("should show system role label", () => {
      render(<ChatPage />);
      expect(screen.getByText("System")).toBeInTheDocument();
    });

    it("should render the welcome message text", () => {
      render(<ChatPage />);
      expect(screen.getByText(/Chetak AI Assistant/)).toBeInTheDocument();
    });
  });

  describe("suggestion chips", () => {
    it("should render suggestion buttons for first-time users", () => {
      render(<ChatPage />);
      expect(screen.getByText("What's my P&L today?")).toBeInTheDocument();
      expect(screen.getByText("Show open positions")).toBeInTheDocument();
    });

    it("should fill input when a suggestion is clicked", () => {
      render(<ChatPage />);
      fireEvent.click(screen.getByText("What's my P&L today?"));
      const input = screen.getByPlaceholderText("Ask anything about your portfolio...") as HTMLInputElement;
      expect(input.value).toBe("What's my P&L today?");
    });
  });

  describe("message input", () => {
    it("should update input value on typing", () => {
      render(<ChatPage />);
      const input = screen.getByPlaceholderText("Ask anything about your portfolio...");
      fireEvent.change(input, { target: { value: "Hello" } });
      expect(input).toHaveValue("Hello");
    });

    it("should disable send button when input is empty", () => {
      render(<ChatPage />);
      // The send button is icon-only, find it by role
      const buttons = screen.getAllByRole("button");
      const sendBtn = buttons.find((b) => b.querySelector(".lucide-send") || b.closest("[disabled]") !== null);
      // Icon button — check all buttons, find the one at the end that's disabled
      const lastButton = buttons[buttons.length - 1];
      expect(lastButton).toBeDisabled();
    });
  });

  describe("message sending", () => {
    it("should show user message after sending", async () => {
      render(<ChatPage />);
      const input = screen.getByPlaceholderText("Ask anything about your portfolio...");
      fireEvent.change(input, { target: { value: "What's my P&L?" } });

      // Find send button (icon button after input)
      const buttons = screen.getAllByRole("button");
      const sendBtn = buttons[buttons.length - 1]; // Last button is Send
      fireEvent.click(sendBtn);

      await waitFor(() => {
        expect(screen.getByText("What's my P&L?")).toBeInTheDocument();
      });
    });

    it("should clear input after sending", async () => {
      render(<ChatPage />);
      const input = screen.getByPlaceholderText("Ask anything about your portfolio...") as HTMLInputElement;
      fireEvent.change(input, { target: { value: "Show positions" } });

      const buttons = screen.getAllByRole("button");
      const sendBtn = buttons[buttons.length - 1];
      fireEvent.click(sendBtn);

      await waitFor(() => {
        expect(input.value).toBe("");
      });
    });
  });
});
