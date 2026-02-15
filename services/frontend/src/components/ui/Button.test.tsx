/**
 * Tests for Button component.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@/test/utils/render";
import Button from "./Button";

describe("Button", () => {
  describe("rendering", () => {
    it("should render with children", () => {
      render(<Button>Click me</Button>);

      expect(screen.getByRole("button")).toHaveTextContent("Click me");
    });

    it("should have type button by default", () => {
      render(<Button>Test</Button>);

      expect(screen.getByRole("button")).toHaveAttribute("type", "button");
    });

    it("should allow type override", () => {
      render(<Button type="submit">Submit</Button>);

      expect(screen.getByRole("button")).toHaveAttribute("type", "submit");
    });
  });

  describe("variants", () => {
    it("should render primary variant by default", () => {
      render(<Button>Primary</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("bg-indigo");
    });

    it("should render secondary variant", () => {
      render(<Button variant="secondary">Secondary</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("bg-surface");
    });

    it("should render danger variant", () => {
      render(<Button variant="danger">Delete</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("bg-red");
    });

    it("should render ghost variant", () => {
      render(<Button variant="ghost">Ghost</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("bg-transparent");
    });
  });

  describe("sizes", () => {
    it("should render medium size by default", () => {
      render(<Button>Medium</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("px-4");
    });

    it("should render small size", () => {
      render(<Button size="sm">Small</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("px-3");
    });

    it("should render large size", () => {
      render(<Button size="lg">Large</Button>);

      const button = screen.getByRole("button");
      expect(button.className).toContain("px-6");
    });
  });

  describe("loading state", () => {
    it("should show loading spinner when loading", () => {
      render(<Button loading>Loading</Button>);

      expect(screen.getByRole("button")).toBeDisabled();
      // The Loader2 icon should be present
      const svg = screen.getByRole("button").querySelector("svg");
      expect(svg).toBeInTheDocument();
    });

    it("should be disabled when loading", () => {
      render(<Button loading>Submit</Button>);

      expect(screen.getByRole("button")).toBeDisabled();
    });
  });

  describe("disabled state", () => {
    it("should be disabled when disabled prop is true", () => {
      render(<Button disabled>Disabled</Button>);

      expect(screen.getByRole("button")).toBeDisabled();
    });

    it("should have cursor-not-allowed class when disabled", () => {
      render(<Button disabled>Disabled</Button>);

      expect(screen.getByRole("button")).toHaveClass("cursor-not-allowed");
    });
  });

  describe("interactions", () => {
    it("should call onClick handler when clicked", () => {
      const handleClick = vi.fn();
      render(<Button onClick={handleClick}>Click</Button>);

      fireEvent.click(screen.getByRole("button"));

      expect(handleClick).toHaveBeenCalledTimes(1);
    });

    it("should not call onClick when disabled", () => {
      const handleClick = vi.fn();
      render(
        <Button disabled onClick={handleClick}>
          Click
        </Button>
      );

      fireEvent.click(screen.getByRole("button"));

      expect(handleClick).not.toHaveBeenCalled();
    });

    it("should not call onClick when loading", () => {
      const handleClick = vi.fn();
      render(
        <Button loading onClick={handleClick}>
          Click
        </Button>
      );

      fireEvent.click(screen.getByRole("button"));

      expect(handleClick).not.toHaveBeenCalled();
    });
  });

  describe("custom className", () => {
    it("should apply custom className", () => {
      render(<Button className="custom-class">Custom</Button>);

      expect(screen.getByRole("button")).toHaveClass("custom-class");
    });
  });

  describe("ref forwarding", () => {
    it("should forward ref to button element", () => {
      const ref = { current: null as HTMLButtonElement | null };
      render(<Button ref={ref}>Ref Test</Button>);

      expect(ref.current).toBeInstanceOf(HTMLButtonElement);
    });
  });
});
