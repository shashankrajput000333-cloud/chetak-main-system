import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { VisualBuilder } from "../VisualBuilder";
import { useBuilderStore } from "../useBuilderStore";

// Mock @xyflow/react — React Flow requires DOM measurement APIs not available in jsdom
vi.mock("@xyflow/react", () => {
  const MockReactFlow = ({ children, ...props }: { children?: React.ReactNode; [key: string]: unknown }) => (
    <div data-testid="mock-react-flow" data-props={JSON.stringify({ nodeTypes: !!props.nodeTypes })}>{children}</div>
  );

  const MockReactFlowProvider = ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-react-flow-provider">{children}</div>
  );

  const MockHandle = (props: { type: string; position: string }) => (
    <div data-testid={`handle-${props.type}`} />
  );

  return {
    ReactFlow: MockReactFlow,
    ReactFlowProvider: MockReactFlowProvider,
    Handle: MockHandle,
    Position: { Left: "left", Right: "right", Top: "top", Bottom: "bottom" },
    useNodesState: vi.fn(() => [[], vi.fn(), vi.fn()]),
    useEdgesState: vi.fn(() => [[], vi.fn(), vi.fn()]),
    addEdge: vi.fn((edge: unknown, edges: unknown[]) => [...edges, edge]),
  };
});

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

describe("VisualBuilder", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useBuilderStore.getState().reset();
  });

  it("renders the block palette", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("block-palette")).toBeInTheDocument();
  });

  it("renders condition blocks in palette", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("palette-rsi_check")).toBeInTheDocument();
    expect(screen.getByTestId("palette-macd_cross")).toBeInTheDocument();
    expect(screen.getByTestId("palette-bb_breakout")).toBeInTheDocument();
    expect(screen.getByTestId("palette-volume_spike")).toBeInTheDocument();
    expect(screen.getByTestId("palette-regime_filter")).toBeInTheDocument();
    expect(screen.getByTestId("palette-price_vs_vwap")).toBeInTheDocument();
    expect(screen.getByTestId("palette-adx_trend")).toBeInTheDocument();
  });

  it("renders action blocks in palette", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("palette-buy")).toBeInTheDocument();
    expect(screen.getByTestId("palette-sell")).toBeInTheDocument();
  });

  it("renders exit blocks in palette", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("palette-stop_loss")).toBeInTheDocument();
    expect(screen.getByTestId("palette-take_profit")).toBeInTheDocument();
    expect(screen.getByTestId("palette-trailing_stop")).toBeInTheDocument();
    expect(screen.getByTestId("palette-time_exit")).toBeInTheDocument();
  });

  it("renders the React Flow canvas", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("mock-react-flow")).toBeInTheDocument();
  });

  it("renders the parameter editor panel", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("param-panel")).toBeInTheDocument();
  });

  it("renders the compile bar with button", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByTestId("compile-bar")).toBeInTheDocument();
    expect(screen.getByTestId("compile-btn")).toBeInTheDocument();
  });

  it("shows placeholder text in parameter panel when no node selected", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByText(/select a block to edit/i)).toBeInTheDocument();
  });

  it("palette items are categorized with correct headers", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByText("Conditions")).toBeInTheDocument();
    expect(screen.getByText("Actions")).toBeInTheDocument();
    expect(screen.getByText("Exits")).toBeInTheDocument();
  });

  it("palette items show descriptions", () => {
    renderWithProviders(<VisualBuilder />);
    expect(screen.getByText("Relative Strength Index threshold check")).toBeInTheDocument();
    expect(screen.getByText("Enter a long position")).toBeInTheDocument();
    expect(screen.getByText("Fixed percentage stop loss")).toBeInTheDocument();
  });
});
