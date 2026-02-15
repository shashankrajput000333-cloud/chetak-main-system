/**
 * Tests for Badge component.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import Badge from "./Badge";

describe("Badge", () => {
  describe("rendering", () => {
    it("should render with text", () => {
      render(<Badge>Active</Badge>);

      expect(screen.getByText("Active")).toBeInTheDocument();
    });

    it("should apply custom className", () => {
      render(<Badge className="custom-class">Test</Badge>);

      expect(screen.getByText("Test")).toHaveClass("custom-class");
    });
  });

  describe("variants", () => {
    it("should render default variant", () => {
      render(<Badge>Default</Badge>);

      const badge = screen.getByText("Default");
      expect(badge.className).toContain("bg-slate");
    });

    it("should render success variant", () => {
      render(<Badge variant="success">Success</Badge>);

      const badge = screen.getByText("Success");
      expect(badge.className).toContain("bg-green");
    });

    it("should render warning variant", () => {
      render(<Badge variant="warning">Warning</Badge>);

      const badge = screen.getByText("Warning");
      expect(badge.className).toContain("bg-yellow");
    });

    it("should render danger variant", () => {
      render(<Badge variant="danger">Danger</Badge>);

      const badge = screen.getByText("Danger");
      expect(badge.className).toContain("bg-red");
    });

    it("should render info variant", () => {
      render(<Badge variant="info">Info</Badge>);

      const badge = screen.getByText("Info");
      expect(badge.className).toContain("bg-blue");
    });
  });

  describe("sizes", () => {
    it("should render small size", () => {
      render(<Badge size="sm">Small</Badge>);

      const badge = screen.getByText("Small");
      expect(badge.className).toContain("text-xs");
    });

    it("should render medium size by default", () => {
      render(<Badge>Medium</Badge>);

      const badge = screen.getByText("Medium");
      expect(badge.className).toContain("text-xs");
    });
  });

  describe("dot indicator", () => {
    it("should render dot when dot prop is true", () => {
      render(<Badge dot>With Dot</Badge>);

      const badge = screen.getByText("With Dot");
      const dot = badge.querySelector("span");
      expect(dot).toBeInTheDocument();
    });
  });
});
