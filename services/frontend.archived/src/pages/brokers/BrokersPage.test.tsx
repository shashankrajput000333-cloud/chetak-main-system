/**
 * Tests for BrokersPage v3.0 (Glass Cockpit — read-only).
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import BrokersPage from "./BrokersPage";

// BrokersPage falls back to MOCK_BROKERS (Fyers, Zerodha, Upstox, Shoonya)
// when the API query fails (no backend in test environment).

describe("BrokersPage v3.0", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<BrokersPage />);
      expect(screen.getByText("Brokers")).toBeInTheDocument();
    });

    it("should render four broker cards", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("Fyers")).toBeInTheDocument();
        expect(screen.getByText("Zerodha")).toBeInTheDocument();
        expect(screen.getByText("Upstox")).toBeInTheDocument();
        expect(screen.getByText("Shoonya")).toBeInTheDocument();
      });
    });

    it("should display AI Chat guidance text", () => {
      render(<BrokersPage />);
      expect(
        screen.getByText(/use ai chat to manage broker connections/i),
      ).toBeInTheDocument();
    });
  });

  describe("broker connection status", () => {
    it("should display Connected status for Fyers (mock data)", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const connected = screen.getAllByText("Connected");
        expect(connected.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display Disconnected status for at least one broker (mock data)", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const disconnected = screen.getAllByText("Disconnected");
        expect(disconnected.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display subscribed symbols count for connected broker", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("120")).toBeInTheDocument();
      });
    });

    it("should display last tick time for connected broker", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("2s ago")).toBeInTheDocument();
      });
    });
  });

  describe("broker card metadata", () => {
    it("should display Subscribed symbols label on each card", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const labels = screen.getAllByText("Subscribed symbols");
        expect(labels.length).toBe(4);
      });
    });

    it("should display Last tick label on each card", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const labels = screen.getAllByText("Last tick");
        expect(labels.length).toBe(4);
      });
    });

    it("should display N/A for disconnected broker last tick", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const naValues = screen.getAllByText("N/A");
        expect(naValues.length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe("broker avatar initials", () => {
    it("should display initial F for Fyers", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("F")).toBeInTheDocument();
      });
    });

    it("should display initial Z for Zerodha", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("Z")).toBeInTheDocument();
      });
    });

    it("should display initial U for Upstox", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("U")).toBeInTheDocument();
      });
    });

    it("should display initial S for Shoonya", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("S")).toBeInTheDocument();
      });
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have any Credentials buttons", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("Fyers")).toBeInTheDocument();
      });
      expect(screen.queryAllByRole("button", { name: /credentials/i })).toHaveLength(0);
    });

    it("should NOT have any Test Connection buttons", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("Fyers")).toBeInTheDocument();
      });
      expect(screen.queryAllByRole("button", { name: /test connection/i })).toHaveLength(0);
    });

    it("should NOT have a credential modal", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getByText("Fyers")).toBeInTheDocument();
      });
      expect(screen.queryByText("Manage Credentials")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("API Key")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("API Secret")).not.toBeInTheDocument();
    });
  });
});
