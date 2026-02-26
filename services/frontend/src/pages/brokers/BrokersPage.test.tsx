/**
 * Tests for BrokersPage.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import BrokersPage from "./BrokersPage";

// BrokersPage falls back to MOCK_BROKERS (Fyers, Zerodha, Upstox, Shoonya)
// when the API query fails (no backend in test environment).

describe("BrokersPage", () => {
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

  describe("credentials button", () => {
    it("should display four Credentials buttons (one per broker)", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const buttons = screen.getAllByRole("button", { name: /credentials/i });
        expect(buttons.length).toBe(4);
      });
    });

    it("should open credential modal when Credentials button is clicked", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByText("Manage Credentials")).toBeInTheDocument();
      });
    });

    it("should show broker name in credential modal description", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByText(/update api credentials for/i)).toBeInTheDocument();
      });
    });
  });

  describe("credential modal", () => {
    it("should display API Key input field in the modal", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByLabelText("API Key")).toBeInTheDocument();
      });
    });

    it("should display API Secret input field in the modal", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByLabelText("API Secret")).toBeInTheDocument();
      });
    });

    it("should display TOTP Secret input field in the modal", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByLabelText("TOTP Secret (optional)")).toBeInTheDocument();
      });
    });

    it("should display Save and Cancel buttons in the modal", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /save/i })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /cancel/i })).toBeInTheDocument();
      });
    });

    it("should close the modal when Cancel is clicked", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        expect(screen.getAllByRole("button", { name: /credentials/i }).length).toBe(4);
      });
      fireEvent.click(screen.getAllByRole("button", { name: /credentials/i })[0]);
      await waitFor(() => {
        expect(screen.getByText("Manage Credentials")).toBeInTheDocument();
      });
      fireEvent.click(screen.getByRole("button", { name: /cancel/i }));
      await waitFor(() => {
        expect(screen.queryByText("Manage Credentials")).not.toBeInTheDocument();
      });
    });
  });

  describe("test connection button", () => {
    it("should display four test connection (Wifi) icon buttons", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const btns = screen.getAllByRole("button", { name: /test connection/i });
        expect(btns.length).toBe(4);
      });
    });

    it("should have enabled test connection buttons by default", async () => {
      render(<BrokersPage />);
      await waitFor(() => {
        const btns = screen.getAllByRole("button", { name: /test connection/i });
        btns.forEach(function(btn) {
          expect(btn).not.toBeDisabled();
        });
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
});
