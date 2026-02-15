/**
 * Tests for Input component.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@/test/utils/render";
import Input from "./Input";

describe("Input", () => {
  describe("rendering", () => {
    it("should render input element", () => {
      render(<Input placeholder="Enter text" />);

      expect(screen.getByPlaceholderText("Enter text")).toBeInTheDocument();
    });

    it("should render with label", () => {
      render(<Input label="Username" />);

      expect(screen.getByText("Username")).toBeInTheDocument();
    });

    it("should apply custom className", () => {
      render(<Input className="custom-class" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveClass("custom-class");
    });
  });

  describe("types", () => {
    it("should render text input by default", () => {
      render(<Input data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveAttribute("type", "text");
    });

    it("should render password input", () => {
      render(<Input type="password" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveAttribute("type", "password");
    });

    it("should render number input", () => {
      render(<Input type="number" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveAttribute("type", "number");
    });

    it("should render email input", () => {
      render(<Input type="email" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveAttribute("type", "email");
    });
  });

  describe("error state", () => {
    it("should show error message", () => {
      render(<Input error="This field is required" />);

      expect(screen.getByText("This field is required")).toBeInTheDocument();
    });

    it("should have error styling when error is present", () => {
      render(<Input error="Error" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveClass("border-red-500");
    });
  });

  describe("interactions", () => {
    it("should handle onChange", () => {
      const handleChange = vi.fn();
      render(<Input onChange={handleChange} data-testid="input" />);

      fireEvent.change(screen.getByTestId("input"), {
        target: { value: "test" },
      });

      expect(handleChange).toHaveBeenCalled();
    });

    it("should handle onBlur", () => {
      const handleBlur = vi.fn();
      render(<Input onBlur={handleBlur} data-testid="input" />);

      fireEvent.blur(screen.getByTestId("input"));

      expect(handleBlur).toHaveBeenCalled();
    });

    it("should handle onFocus", () => {
      const handleFocus = vi.fn();
      render(<Input onFocus={handleFocus} data-testid="input" />);

      fireEvent.focus(screen.getByTestId("input"));

      expect(handleFocus).toHaveBeenCalled();
    });
  });

  describe("disabled state", () => {
    it("should be disabled when disabled prop is true", () => {
      render(<Input disabled data-testid="input" />);

      expect(screen.getByTestId("input")).toBeDisabled();
    });
  });

  describe("required state", () => {
    it("should be required when required prop is true", () => {
      render(<Input required data-testid="input" />);

      expect(screen.getByTestId("input")).toBeRequired();
    });
  });

  describe("value handling", () => {
    it("should display controlled value", () => {
      render(<Input value="controlled value" onChange={() => {}} data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveValue("controlled value");
    });

    it("should handle defaultValue", () => {
      render(<Input defaultValue="default" data-testid="input" />);

      expect(screen.getByTestId("input")).toHaveValue("default");
    });
  });

  describe("ref forwarding", () => {
    it("should forward ref to input element", () => {
      const ref = { current: null as HTMLInputElement | null };
      render(<Input ref={ref} />);

      expect(ref.current).toBeInstanceOf(HTMLInputElement);
    });
  });

  describe("error text", () => {
    it("should show error text as helper text", () => {
      render(<Input error="Enter your email address" />);

      expect(screen.getByText("Enter your email address")).toBeInTheDocument();
    });
  });
});
