/**
 * Tests for SystemHealthPage.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import SystemHealthPage from "./SystemHealthPage";

// Need to wait for TextGenerateEffect animation start

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({
      data: {
        containers: [
          { name: "vault", codename: "vault", status: "healthy", port: 5432 },
          { name: "pulse", codename: "pulse", status: "healthy", port: 6379 },
          { name: "herald", codename: "herald", status: "healthy", port: 9092 },
          { name: "scout", codename: "scout", status: "healthy", port: 8001 },
          { name: "forge", codename: "forge", status: "healthy", port: 8000 },
          { name: "brain", codename: "brain", status: "healthy", port: 8002 },
          { name: "rider", codename: "rider", status: "healthy", port: 9100 },
          { name: "arena", codename: "arena", status: "healthy", port: 8003 },
          { name: "visor", codename: "visor", status: "healthy", port: 3000 },
        ],
        celery: { workers: 2, active_tasks: 1, queued_tasks: 0 },
        kafka: { connected: true, consumer_lag: 0 },
        database: { connected: true, pool_size: 5, pool_free: 3 },
        redis: { connected: true, used_memory_mb: 13.1 },
        overall: "healthy",
      },
    }),
  },
}));

describe("SystemHealthPage", () => {
  describe("rendering", () => {
    it("should render the page heading", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText((_, el) => el?.tagName === "H1" && /System Health/.test(el.textContent ?? ""))).toBeInTheDocument();
      });
    });

    it("should display infrastructure monitoring subtitle", () => {
      render(<SystemHealthPage />);
      expect(screen.getByText("Infrastructure Monitoring")).toBeInTheDocument();
    });
  });

  describe("container status", () => {
    it("should show all healthy badge when all containers are healthy", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("9/9 HEALTHY")).toBeInTheDocument();
      });
    });

    it("should display container codenames", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("vault")).toBeInTheDocument();
        expect(screen.getByText("forge")).toBeInTheDocument();
        expect(screen.getByText("brain")).toBeInTheDocument();
        expect(screen.getByText("visor")).toBeInTheDocument();
      });
    });

    it("should display container ports", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText(":5432")).toBeInTheDocument();
        expect(screen.getByText(":8000")).toBeInTheDocument();
      });
    });
  });

  describe("infrastructure metrics", () => {
    it("should display DB pool info", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("2/5 active")).toBeInTheDocument();
      });
    });

    it("should display Redis memory usage", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("13.1 MB")).toBeInTheDocument();
      });
    });

    it("should display Kafka lag", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("0")).toBeInTheDocument();
      });
    });

    it("should display Celery worker count", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("2 workers")).toBeInTheDocument();
      });
    });

    it("should show connected badges for healthy services", async () => {
      render(<SystemHealthPage />);
      await waitFor(() => {
        const connectedBadges = screen.getAllByText("connected");
        expect(connectedBadges.length).toBeGreaterThanOrEqual(2);
      });
    });
  });
});
