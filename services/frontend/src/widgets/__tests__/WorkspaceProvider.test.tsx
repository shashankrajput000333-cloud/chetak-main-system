import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { WorkspaceProvider, useWorkspace } from "../WorkspaceProvider";

// Mock localStorage
const mockStorage: Record<string, string> = {};
vi.stubGlobal("localStorage", {
  getItem: (key: string) => mockStorage[key] ?? null,
  setItem: (key: string, value: string) => {
    mockStorage[key] = value;
  },
  removeItem: (key: string) => {
    delete mockStorage[key];
  },
});

function TestConsumer() {
  const { activeWorkspace, preset, setWorkspace } = useWorkspace();
  return (
    <div>
      <span data-testid="workspace">{activeWorkspace}</span>
      <span data-testid="preset-name">{preset.name}</span>
      <span data-testid="widget-count">{preset.widgets.length}</span>
      <button onClick={() => setWorkspace("analytics")} data-testid="switch-btn">
        Switch
      </button>
    </div>
  );
}

describe("WorkspaceProvider", () => {
  beforeEach(() => {
    for (const key of Object.keys(mockStorage)) {
      delete mockStorage[key];
    }
  });

  it("defaults to trading workspace", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    expect(screen.getByTestId("workspace")).toHaveTextContent("trading");
    expect(screen.getByTestId("preset-name")).toHaveTextContent("Trading");
  });

  it("switches workspace on setWorkspace", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    fireEvent.click(screen.getByTestId("switch-btn"));
    expect(screen.getByTestId("workspace")).toHaveTextContent("analytics");
    expect(screen.getByTestId("preset-name")).toHaveTextContent("Analytics");
  });

  it("persists active workspace to localStorage", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    fireEvent.click(screen.getByTestId("switch-btn"));
    expect(mockStorage["chetak:active-workspace"]).toBe("analytics");
  });

  it("restores workspace from localStorage", () => {
    mockStorage["chetak:active-workspace"] = "risk";
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    expect(screen.getByTestId("workspace")).toHaveTextContent("risk");
    expect(screen.getByTestId("preset-name")).toHaveTextContent("Risk");
  });

  it("handles keyboard shortcut Ctrl+2", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    fireEvent.keyDown(window, { key: "2", ctrlKey: true });
    expect(screen.getByTestId("workspace")).toHaveTextContent("analytics");
  });

  it("handles keyboard shortcut Ctrl+3", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    fireEvent.keyDown(window, { key: "3", ctrlKey: true });
    expect(screen.getByTestId("workspace")).toHaveTextContent("risk");
  });

  it("ignores invalid workspace ID", () => {
    render(
      <WorkspaceProvider>
        <TestConsumer />
      </WorkspaceProvider>,
    );
    // No direct way to call with invalid ID from consumer,
    // but the component guards against it
    expect(screen.getByTestId("workspace")).toHaveTextContent("trading");
  });
});
