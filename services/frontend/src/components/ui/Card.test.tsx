/**
 * Tests for Card component.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import Card from "./Card";

describe("Card", () => {
  describe("rendering", () => {
    it("should render children", () => {
      render(<Card>Card content</Card>);

      expect(screen.getByText("Card content")).toBeInTheDocument();
    });

    it("should render with custom className", () => {
      const { container } = render(<Card className="custom-class">Content</Card>);

      const card = container.firstChild as HTMLElement;
      expect(card).toHaveClass("custom-class");
    });
  });

  describe("title", () => {
    it("should render title when provided", () => {
      render(<Card title="Test Title">Content</Card>);

      expect(screen.getByText("Test Title")).toBeInTheDocument();
    });

    it("should not render title section when title is not provided", () => {
      render(<Card>Content only</Card>);

      expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    });

    it("should render ReactNode as title", () => {
      render(
        <Card title={<span data-testid="custom-title">Custom Title</span>}>
          Content
        </Card>
      );

      expect(screen.getByTestId("custom-title")).toBeInTheDocument();
    });
  });

  describe("actions", () => {
    it("should render actions when provided with title", () => {
      render(
        <Card
          title="Title"
          actions={<button data-testid="action-btn">Action</button>}
        >
          Content
        </Card>
      );

      expect(screen.getByTestId("action-btn")).toBeInTheDocument();
    });

    it("should not render actions without title", () => {
      render(
        <Card actions={<button data-testid="action-btn">Action</button>}>
          Content
        </Card>
      );

      // Actions shouldn't appear without title
      expect(screen.queryByTestId("action-btn")).not.toBeInTheDocument();
    });

    it("should render multiple action buttons", () => {
      render(
        <Card
          title="Title"
          actions={
            <>
              <button data-testid="edit-btn">Edit</button>
              <button data-testid="delete-btn">Delete</button>
            </>
          }
        >
          Content
        </Card>
      );

      expect(screen.getByTestId("edit-btn")).toBeInTheDocument();
      expect(screen.getByTestId("delete-btn")).toBeInTheDocument();
    });
  });

  describe("styling", () => {
    it("should have rounded corners", () => {
      render(<Card><span data-testid="content">Content</span></Card>);

      const card = screen.getByTestId("content").parentElement;
      expect(card).toHaveClass("rounded-xl");
    });

    it("should have border", () => {
      render(<Card><span data-testid="content">Content</span></Card>);

      const card = screen.getByTestId("content").parentElement;
      expect(card).toHaveClass("border");
    });

    it("should have padding", () => {
      render(<Card><span data-testid="content">Content</span></Card>);

      const card = screen.getByTestId("content").parentElement;
      expect(card).toHaveClass("p-5");
    });
  });

  describe("complex content", () => {
    it("should render complex children", () => {
      render(
        <Card title="Dashboard">
          <div data-testid="stats">
            <span>Total: 100</span>
            <span>Active: 50</span>
          </div>
        </Card>
      );

      expect(screen.getByTestId("stats")).toBeInTheDocument();
      expect(screen.getByText("Total: 100")).toBeInTheDocument();
    });
  });
});
