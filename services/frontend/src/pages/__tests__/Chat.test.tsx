import { describe, it, expect } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import Chat from "../Chat";

describe("Chat Page", () => {
  it("renders the page with chat testid", () => {
    renderWithProviders(<Chat />);
    expect(screen.getByTestId("page-chat")).toBeInTheDocument();
  });

  it("displays the page title", () => {
    renderWithProviders(<Chat />);
    expect(screen.getByText("AI Chat")).toBeInTheDocument();
  });

  it("displays the description text", () => {
    renderWithProviders(<Chat />);
    expect(
      screen.getByText(/Full-screen AI Chat/),
    ).toBeInTheDocument();
  });
});
