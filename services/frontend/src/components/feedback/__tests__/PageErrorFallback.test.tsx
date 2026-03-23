import { describe, it, expect, vi } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { PageErrorFallback } from "../PageErrorFallback";

// Mock useNavigate
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...(actual as object),
    useNavigate: () => mockNavigate,
  };
});

describe("PageErrorFallback", () => {
  beforeEach(() => {
    mockNavigate.mockClear();
  });

  it("renders the fallback with testid", () => {
    renderWithProviders(<PageErrorFallback />);
    expect(screen.getByTestId("page-error-fallback")).toBeInTheDocument();
  });

  it("displays generic message when no pageName", () => {
    renderWithProviders(<PageErrorFallback />);
    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
  });

  it("displays page-specific message when pageName given", () => {
    renderWithProviders(<PageErrorFallback pageName="Analytics" />);
    expect(
      screen.getByText("Analytics encountered an error"),
    ).toBeInTheDocument();
  });

  it("displays error message when error provided", () => {
    const err = new Error("Test crash message");
    renderWithProviders(<PageErrorFallback error={err} />);
    expect(screen.getByText("Test crash message")).toBeInTheDocument();
  });

  it("shows retry button when onRetry provided", () => {
    const onRetry = vi.fn();
    renderWithProviders(<PageErrorFallback onRetry={onRetry} />);
    const retryBtn = screen.getByTestId("error-retry-btn");
    expect(retryBtn).toBeInTheDocument();
    fireEvent.click(retryBtn);
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("does not show retry button when onRetry not provided", () => {
    renderWithProviders(<PageErrorFallback />);
    expect(screen.queryByTestId("error-retry-btn")).not.toBeInTheDocument();
  });

  it("navigates to dashboard on home button click", () => {
    renderWithProviders(<PageErrorFallback />);
    const homeBtn = screen.getByTestId("error-home-btn");
    fireEvent.click(homeBtn);
    expect(mockNavigate).toHaveBeenCalledWith("/");
  });

  it("displays resilience message", () => {
    renderWithProviders(<PageErrorFallback />);
    expect(
      screen.getByText(/Other parts of the platform remain operational/),
    ).toBeInTheDocument();
  });
});
