import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { StatusBar } from "../StatusBar";

describe("StatusBar", () => {
  it("renders the statusbar", () => {
    render(<StatusBar />);
    expect(screen.getByTestId("statusbar")).toBeInTheDocument();
  });

  it("renders service status dots", () => {
    render(<StatusBar />);
    expect(screen.getByTestId("status-ws")).toBeInTheDocument();
    expect(screen.getByTestId("status-redis")).toBeInTheDocument();
    expect(screen.getByTestId("status-db")).toBeInTheDocument();
    expect(screen.getByTestId("status-kafka")).toBeInTheDocument();
    expect(screen.getByTestId("status-broker")).toBeInTheDocument();
  });

  it("renders IST clock", () => {
    render(<StatusBar />);
    expect(screen.getByTestId("ist-clock")).toBeInTheDocument();
    expect(screen.getByTestId("ist-clock").textContent).toMatch(/IST/);
  });

  it("displays version indicator", () => {
    render(<StatusBar />);
    expect(screen.getByText("Chetak v4.1")).toBeInTheDocument();
  });
});
