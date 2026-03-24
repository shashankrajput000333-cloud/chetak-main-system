import { describe, it, expect } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import Activity from "../Activity";

describe("Activity Page", () => {
  it("renders the page with activity testid", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("page-activity")).toBeInTheDocument();
  });

  it("displays the page title", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByText(/Activity/)).toBeInTheDocument();
  });

  it("displays the description text", () => {
    renderWithProviders(<Activity />);
    expect(
      screen.getByText(/Real-time event monitoring/),
    ).toBeInTheDocument();
  });

  it("renders the metric strip", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("activity-metric-strip")).toBeInTheDocument();
  });

  it("renders the activity tabs", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("activity-tabs")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-all")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-signals")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-orders")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-risk")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-system")).toBeInTheDocument();
  });

  it("renders the filter bar with search input", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("filter-bar")).toBeInTheDocument();
    expect(screen.getByTestId("search-input")).toBeInTheDocument();
  });

  it("renders severity filter buttons", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("severity-filter-info")).toBeInTheDocument();
    expect(screen.getByTestId("severity-filter-warn")).toBeInTheDocument();
    expect(screen.getByTestId("severity-filter-error")).toBeInTheDocument();
    expect(screen.getByTestId("severity-filter-critical")).toBeInTheDocument();
  });

  it("renders the events table with demo data", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("events-table")).toBeInTheDocument();
  });

  it("renders the status chips row", () => {
    renderWithProviders(<Activity />);
    expect(screen.getByTestId("status-chips")).toBeInTheDocument();
  });
});
