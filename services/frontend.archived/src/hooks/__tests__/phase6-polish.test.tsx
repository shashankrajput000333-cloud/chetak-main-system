/**
 * Phase 6 Polish tests: E3 keyboard nav, E15 virtualized table, E14/E16 accessibility toggles.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { renderHook, act } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => ({
  ...(await vi.importActual("react-router-dom")),
  useNavigate: () => mockNavigate,
}));

import { useStrategyKeyboardNav } from "../useStrategyKeyboardNav";
import { VirtualizedTable } from "@/components/trading/virtualized-table";
import { AccessibilityToggles } from "@/components/trading/accessibility-toggles";

// ─────────────────────────────────────────────────────────
// Helper: fire keyboard event on document
// ─────────────────────────────────────────────────────────
function fireKey(key: string) {
  document.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
}

// ─────────────────────────────────────────────────────────
// E3: useStrategyKeyboardNav
// ─────────────────────────────────────────────────────────

describe("useStrategyKeyboardNav (E3)", () => {
  const strategies = [
    { id: "strat-a" },
    { id: "strat-b" },
    { id: "strat-c" },
  ];

  beforeEach(() => {
    mockNavigate.mockClear();
  });

  it("should start with selectedIndex = -1", () => {
    const { result } = renderHook(() => useStrategyKeyboardNav(strategies));
    expect(result.current.selectedIndex).toBe(-1);
  });

  it("should increment index on j key", () => {
    const { result } = renderHook(() => useStrategyKeyboardNav(strategies));
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(0);
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(1);
  });

  it("should decrement index on k key", () => {
    const { result } = renderHook(() => useStrategyKeyboardNav(strategies));
    act(() => fireKey("j")); // 0
    act(() => fireKey("j")); // 1
    act(() => fireKey("k")); // 0
    expect(result.current.selectedIndex).toBe(0);
  });

  it("should navigate to strategy detail on Enter", () => {
    const { result } = renderHook(() => useStrategyKeyboardNav(strategies));
    act(() => fireKey("j")); // select strat-a
    act(() => fireKey("Enter"));
    expect(mockNavigate).toHaveBeenCalledWith("/strategies/strat-a");
  });

  it("should clear selection on Escape", () => {
    const { result } = renderHook(() => useStrategyKeyboardNav(strategies));
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(0);
    act(() => fireKey("Escape"));
    expect(result.current.selectedIndex).toBe(-1);
  });
});

// ─────────────────────────────────────────────────────────
// E15: VirtualizedTable
// ─────────────────────────────────────────────────────────

describe("VirtualizedTable (E15)", () => {
  const data = Array.from({ length: 100 }, (_, i) => ({
    id: i,
    name: `Item ${i}`,
  }));

  it("should render with data-testid", () => {
    render(
      <VirtualizedTable
        data={data}
        renderRow={(item) => <span>{item.name}</span>}
      />,
    );
    expect(screen.getByTestId("virtualized-table")).toBeInTheDocument();
  });

  it("should render header when provided", () => {
    render(
      <VirtualizedTable
        data={data}
        header={<span>Table Header</span>}
        renderRow={(item) => <span>{item.name}</span>}
      />,
    );
    expect(screen.getByText("Table Header")).toBeInTheDocument();
  });

  it("should render visible rows", () => {
    render(
      <VirtualizedTable
        data={data}
        rowHeight={40}
        maxHeight={200}
        overscan={2}
        renderRow={(item) => <span>{item.name}</span>}
      />,
    );
    // With maxHeight=200, rowHeight=40 => ~5 visible + 2*2 overscan = 9 rows
    expect(screen.getByText("Item 0")).toBeInTheDocument();
    expect(screen.getByText("Item 5")).toBeInTheDocument();
    // Items far beyond visible range should not be rendered
    expect(screen.queryByText("Item 50")).not.toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E14/E16: AccessibilityToggles
// ─────────────────────────────────────────────────────────

describe("AccessibilityToggles (E14/E16)", () => {
  it("should render all toggles", () => {
    render(
      <MemoryRouter>
        <AccessibilityToggles />
      </MemoryRouter>,
    );
    expect(screen.getByText("Color-blind mode")).toBeInTheDocument();
    expect(screen.getByText("Reduced motion")).toBeInTheDocument();
    expect(screen.getByText("Density")).toBeInTheDocument();
  });

  it("should have data-testid", () => {
    render(
      <MemoryRouter>
        <AccessibilityToggles />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("accessibility-toggles")).toBeInTheDocument();
  });

  it("should show density options (compact/normal/relaxed)", () => {
    render(
      <MemoryRouter>
        <AccessibilityToggles />
      </MemoryRouter>,
    );
    expect(screen.getByText("Compact")).toBeInTheDocument();
    expect(screen.getByText("Normal")).toBeInTheDocument();
    expect(screen.getByText("Relaxed")).toBeInTheDocument();
  });

  it("should render color-blind toggle switch", () => {
    render(
      <MemoryRouter>
        <AccessibilityToggles />
      </MemoryRouter>,
    );
    const toggle = screen.getByLabelText("Color-blind mode");
    expect(toggle).toBeInTheDocument();
  });
});
