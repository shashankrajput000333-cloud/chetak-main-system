/**
 * Tests for Badge component.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import Badge from "./Badge";

describe("Badge", () => {
  describe("rendering", () => {
    it("should render with text", () => {
      render(<Badge variant="active">Active</Badge>);

      expect(screen.getByText("Active")).toBeInTheDocument();
    });

    it("should apply custom className", () => {
      render(<Badge variant="info" className="custom-class">Test</Badge>);

      expect(screen.getByText("Test")).toHaveClass("custom-class");
    });
  });

  describe("variants", () => {
    it("should render active variant", () => {
      render(<Badge variant="active">Active</Badge>);

      const badge = screen.getByText("Active");
      expect(badge.className).toContain("bg-emerald");
    });

    it("should render paused variant", () => {
      render(<Badge variant="paused">Paused</Badge>);

      const badge = screen.getByText("Paused");
      expect(badge.className).toContain("bg-amber");
    });

    it("should render stopped variant", () => {
      render(<Badge variant="stopped">Stopped</Badge>);

      const badge = screen.getByText("Stopped");
      expect(badge.className).toContain("bg-slate");
    });

    it("should render error variant", () => {
      render(<Badge variant="error">Error</Badge>);

      const badge = screen.getByText("Error");
      expect(badge.className).toContain("bg-red");
    });

    it("should render pending variant", () => {
      render(<Badge variant="pending">Pending</Badge>);

      const badge = screen.getByText("Pending");
      expect(badge.className).toContain("bg-indigo");
    });

    it("should render info variant", () => {
      render(<Badge variant="info">Info</Badge>);

      const badge = screen.getByText("Info");
      expect(badge.className).toContain("bg-sky");
    });
  });

  describe("styling", () => {
    it("should have text-xs class", () => {
      render(<Badge variant="active">Small</Badge>);

      const badge = screen.getByText("Small");
      expect(badge.className).toContain("text-xs");
    });

    it("should have rounded-full class", () => {
      render(<Badge variant="info">Rounded</Badge>);

      const badge = screen.getByText("Rounded");
      expect(badge.className).toContain("rounded-full");
    });

    it("should have border class", () => {
      render(<Badge variant="active">Border</Badge>);

      const badge = screen.getByText("Border");
      expect(badge.className).toContain("border");
    });
  });
});
