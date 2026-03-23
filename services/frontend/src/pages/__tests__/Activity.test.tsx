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
    expect(screen.getByText("Activity")).toBeInTheDocument();
  });

  it("displays the description text", () => {
    renderWithProviders(<Activity />);
    expect(
      screen.getByText(/Real-time activity feed/),
    ).toBeInTheDocument();
  });
});
