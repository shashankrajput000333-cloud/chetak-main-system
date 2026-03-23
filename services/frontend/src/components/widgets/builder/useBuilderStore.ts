/**
 * useBuilderStore — Local state for the Strategy Builder page.
 *
 * Tracks the current builder mode, parsed/compiled strategy, backtest state,
 * and selected block in the visual builder.
 */
import { create } from "zustand";
import type { ParsedStrategy, BacktestBatchResult, ValidationResult } from "./types";

type BuilderMode = "nl" | "visual";

interface BuilderState {
  /** Current builder mode */
  mode: BuilderMode;
  /** Parsed strategy from NL or compiled from visual */
  parsedStrategy: ParsedStrategy | null;
  /** Whether a strategy parse is in progress */
  isParsing: boolean;
  /** Parse error message */
  parseError: string | null;
  /** Backtest batch status */
  backtestResult: BacktestBatchResult | null;
  /** Whether backtest is running */
  isBacktesting: boolean;
  /** Visual builder validation result */
  validation: ValidationResult | null;
  /** Currently selected node ID in visual builder */
  selectedNodeId: string | null;

  // Actions
  setMode: (mode: BuilderMode) => void;
  setParsedStrategy: (strategy: ParsedStrategy | null) => void;
  setIsParsing: (isParsing: boolean) => void;
  setParseError: (error: string | null) => void;
  setBacktestResult: (result: BacktestBatchResult | null) => void;
  setIsBacktesting: (isBacktesting: boolean) => void;
  setValidation: (validation: ValidationResult | null) => void;
  setSelectedNodeId: (id: string | null) => void;
  reset: () => void;
}

const INITIAL_STATE = {
  mode: "nl" as BuilderMode,
  parsedStrategy: null,
  isParsing: false,
  parseError: null,
  backtestResult: null,
  isBacktesting: false,
  validation: null,
  selectedNodeId: null,
};

export const useBuilderStore = create<BuilderState>((set) => ({
  ...INITIAL_STATE,

  setMode: (mode) => set({ mode }),
  setParsedStrategy: (strategy) => set({ parsedStrategy: strategy, parseError: null }),
  setIsParsing: (isParsing) => set({ isParsing }),
  setParseError: (error) => set({ parseError: error }),
  setBacktestResult: (result) => set({ backtestResult: result }),
  setIsBacktesting: (isBacktesting) => set({ isBacktesting }),
  setValidation: (validation) => set({ validation }),
  setSelectedNodeId: (id) => set({ selectedNodeId: id }),
  reset: () => set(INITIAL_STATE),
}));
