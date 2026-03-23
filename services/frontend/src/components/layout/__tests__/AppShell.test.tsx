import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell } from "../AppShell";

// Mock the child components to isolate AppShell testing
vi.mock("../Sidebar", () => ({
  Sidebar: () => <div data-testid="sidebar">Sidebar</div>,
}));

vi.mock("../TopBar", () => ({
  TopBar: () => <div data-testid="topbar">TopBar</div>,
}));

vi.mock("../StatusBar", () => ({
  StatusBar: () => <div data-testid="statusbar">StatusBar</div>,
}));

vi.mock("../ChatPanel", () => ({
  ChatPanel: () => <div data-testid="chat-panel">ChatPanel</div>,
}));

vi.mock("@/components/ui/sonner", () => ({
  Toaster: () => null,
}));

function renderShell(initialEntry = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<div data-testid="page-dashboard">Dashboard</div>} />
            <Route path="strategies" element={<div data-testid="page-strategies">Strategies</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("AppShell", () => {
  it("renders the app shell container", () => {
    renderShell();
    expect(screen.getByTestId("app-shell")).toBeInTheDocument();
  });

  it("renders sidebar", () => {
    renderShell();
    expect(screen.getByTestId("sidebar")).toBeInTheDocument();
  });

  it("renders topbar", () => {
    renderShell();
    expect(screen.getByTestId("topbar")).toBeInTheDocument();
  });

  it("renders main content area", () => {
    renderShell();
    expect(screen.getByTestId("main-content")).toBeInTheDocument();
  });

  it("renders statusbar", () => {
    renderShell();
    expect(screen.getByTestId("statusbar")).toBeInTheDocument();
  });

  it("renders chat panel", () => {
    renderShell();
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
  });

  it("renders the active route content (Dashboard at /)", () => {
    renderShell("/");
    expect(screen.getByTestId("page-dashboard")).toBeInTheDocument();
  });

  it("renders the Strategies page at /strategies", () => {
    renderShell("/strategies");
    expect(screen.getByTestId("page-strategies")).toBeInTheDocument();
  });
});
