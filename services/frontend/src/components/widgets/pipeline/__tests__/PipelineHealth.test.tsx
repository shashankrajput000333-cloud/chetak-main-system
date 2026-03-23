import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { PipelineHealth } from "../PipelineHealth";

describe("PipelineHealth", () => {
  const MOCK_SUMMARY = {
    total: 27,
    completed: 15,
    failed: 2,
    skipped: 3,
    revoked: 0,
  };

  it("renders summary stats", () => {
    render(<PipelineHealth summary={MOCK_SUMMARY} isLoading={false} />);
    expect(screen.getByTestId("pipeline-health")).toBeInTheDocument();
    expect(screen.getByTestId("health-stat-total")).toHaveTextContent("27");
    expect(screen.getByTestId("health-stat-completed")).toHaveTextContent("15");
    expect(screen.getByTestId("health-stat-failed")).toHaveTextContent("2");
    expect(screen.getByTestId("health-stat-skipped")).toHaveTextContent("3");
  });

  it("renders progress bar", () => {
    render(<PipelineHealth summary={MOCK_SUMMARY} isLoading={false} />);
    expect(screen.getByTestId("pipeline-progress-bar")).toBeInTheDocument();
  });

  it("shows loading state", () => {
    render(<PipelineHealth summary={undefined} isLoading={true} />);
    expect(screen.getByTestId("pipeline-health-loading")).toBeInTheDocument();
  });

  it("shows loading state when summary is undefined", () => {
    render(<PipelineHealth summary={undefined} isLoading={false} />);
    expect(screen.getByTestId("pipeline-health-loading")).toBeInTheDocument();
  });

  it("shows next scheduled task", () => {
    render(<PipelineHealth summary={MOCK_SUMMARY} isLoading={false} />);
    // Should show "Next:" label
    expect(screen.getByTestId("pipeline-next")).toBeInTheDocument();
  });

  it("calculates running count correctly", () => {
    render(<PipelineHealth summary={MOCK_SUMMARY} isLoading={false} />);
    // running = 27 - 15 - 2 - 3 - 0 = 7
    expect(screen.getByTestId("health-stat-running")).toHaveTextContent("7");
  });
});
