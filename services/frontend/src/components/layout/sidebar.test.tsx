import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@/test/utils/render";
import { Sidebar } from "./sidebar";

// Sidebar uses useLocation + useNavigate
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useLocation: () => ({ pathname: "/" }),
  };
});

describe("Sidebar — 5-Zone Navigation", () => {
  describe("zone labels", () => {
    it("should render MONITOR zone heading", () => {
      render(<Sidebar />);
      expect(screen.getByText("Monitor")).toBeInTheDocument();
    });

    it("should render PERFORMANCE zone heading", () => {
      render(<Sidebar />);
      expect(screen.getByText("Performance")).toBeInTheDocument();
    });

    it("should render INTELLIGENCE zone heading", () => {
      render(<Sidebar />);
      // "Intelligence" appears as both zone heading and nav item
      const matches = screen.getAllByText("Intelligence");
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });

    it("should render SYSTEM zone heading", () => {
      render(<Sidebar />);
      expect(screen.getByText("System")).toBeInTheDocument();
    });

    it("should render SIMULATE zone heading", () => {
      render(<Sidebar />);
      expect(screen.getByText("Simulate")).toBeInTheDocument();
    });
  });

  describe("zone 1 — monitor pages", () => {
    it("should have Command Center nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Command Center")).toBeInTheDocument();
    });

    it("should have Strategy Monitor nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Strategy Monitor")).toBeInTheDocument();
    });

    it("should have Market Pulse nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Market Pulse")).toBeInTheDocument();
    });

    it("should have Positions & Orders nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Positions & Orders")).toBeInTheDocument();
    });
  });

  describe("zone 2 — performance pages", () => {
    it("should have Analytics nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Analytics")).toBeInTheDocument();
    });

    it("should have Reports nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Reports")).toBeInTheDocument();
    });

    it("should have Trade Journal nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Trade Journal")).toBeInTheDocument();
    });
  });

  describe("zone 3 — intelligence pages", () => {
    it("should have ML Pipeline nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("ML Pipeline")).toBeInTheDocument();
    });

    it("should have Autonomous Hub nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Autonomous Hub")).toBeInTheDocument();
    });

    it("should have Sentiment nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Sentiment")).toBeInTheDocument();
    });
  });

  describe("zone 4 — system pages", () => {
    it("should have Risk & Compliance nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Risk & Compliance")).toBeInTheDocument();
    });

    it("should have System Health nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("System Health")).toBeInTheDocument();
    });

    it("should have Brokers nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Brokers")).toBeInTheDocument();
    });
  });

  describe("zone 5 — simulate pages", () => {
    it("should have Backtest Results nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Backtest Results")).toBeInTheDocument();
    });

    it("should have Scanner Results nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("Scanner Results")).toBeInTheDocument();
    });
  });

  describe("always visible", () => {
    it("should have AI Chat nav item", () => {
      render(<Sidebar />);
      expect(screen.getByText("AI Chat")).toBeInTheDocument();
    });
  });

  describe("removed pages", () => {
    it("should NOT have Orchestrator (merged into autonomous)", () => {
      render(<Sidebar />);
      expect(screen.queryByText("Orchestrator")).not.toBeInTheDocument();
    });
  });

  describe("collapse", () => {
    it("should render collapse button", () => {
      render(<Sidebar />);
      expect(screen.getByLabelText("Collapse sidebar")).toBeInTheDocument();
    });
  });
});
