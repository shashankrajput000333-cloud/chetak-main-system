/**
 * Tests for strategyStore.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useStrategyStore } from "./strategyStore";
import { createMockStrategy, createMockStrategies } from "@/test/utils/testData";
import type { Strategy, OrchestratorStatus } from "../lib/types";

describe("strategyStore", () => {
  beforeEach(() => {
    // Reset store state before each test
    useStrategyStore.setState({
      strategies: [],
      orchestratorStatus: null,
    });
  });

  describe("initial state", () => {
    it("should have empty strategies array", () => {
      const state = useStrategyStore.getState();
      expect(state.strategies).toEqual([]);
    });

    it("should have null orchestratorStatus", () => {
      const state = useStrategyStore.getState();
      expect(state.orchestratorStatus).toBeNull();
    });
  });

  describe("setStrategies", () => {
    it("should set strategies array", () => {
      const { setStrategies } = useStrategyStore.getState();
      const mockStrategies = createMockStrategies(3) as unknown as Strategy[];

      setStrategies(mockStrategies);

      const state = useStrategyStore.getState();
      expect(state.strategies).toHaveLength(3);
    });

    it("should replace existing strategies", () => {
      const { setStrategies } = useStrategyStore.getState();

      setStrategies(createMockStrategies(5) as unknown as Strategy[]);
      setStrategies(createMockStrategies(2) as unknown as Strategy[]);

      const state = useStrategyStore.getState();
      expect(state.strategies).toHaveLength(2);
    });

    it("should handle empty array", () => {
      const { setStrategies } = useStrategyStore.getState();

      setStrategies(createMockStrategies(3) as unknown as Strategy[]);
      setStrategies([]);

      const state = useStrategyStore.getState();
      expect(state.strategies).toEqual([]);
    });

    it("should preserve strategy properties", () => {
      const { setStrategies } = useStrategyStore.getState();
      const mockStrategy = createMockStrategy({
        name: "Test Strategy",
        type: "momentum",
        status: "deployed",
      });

      setStrategies([mockStrategy as unknown as Strategy]);

      const state = useStrategyStore.getState();
      expect(state.strategies[0]).toMatchObject({
        name: "Test Strategy",
        type: "momentum",
        status: "deployed",
      });
    });
  });

  describe("setOrchestratorStatus", () => {
    it("should set orchestrator status", () => {
      const { setOrchestratorStatus } = useStrategyStore.getState();
      const mockStatus: OrchestratorStatus = {
        sessions: [],
        subscriptions: [],
        conflicts: [],
        active_sessions: 0,
        total_strategies: 0,
      };

      setOrchestratorStatus(mockStatus);

      const state = useStrategyStore.getState();
      expect(state.orchestratorStatus).toEqual(mockStatus);
    });

    it("should update active sessions count", () => {
      const { setOrchestratorStatus } = useStrategyStore.getState();
      const mockStatus: OrchestratorStatus = {
        sessions: [
          {
            session_id: "sess-1",
            strategy_id: "strat-1",
            status: "running",
            started_at: new Date().toISOString(),
          },
        ],
        subscriptions: [],
        conflicts: [],
        active_sessions: 1,
        total_strategies: 5,
      };

      setOrchestratorStatus(mockStatus);

      const state = useStrategyStore.getState();
      expect(state.orchestratorStatus?.active_sessions).toBe(1);
      expect(state.orchestratorStatus?.total_strategies).toBe(5);
    });

    it("should clear status when set to null", () => {
      const { setOrchestratorStatus } = useStrategyStore.getState();

      setOrchestratorStatus({
        sessions: [],
        subscriptions: [],
        conflicts: [],
        active_sessions: 2,
        total_strategies: 10,
      });
      setOrchestratorStatus(null);

      const state = useStrategyStore.getState();
      expect(state.orchestratorStatus).toBeNull();
    });

    it("should handle status with conflicts", () => {
      const { setOrchestratorStatus } = useStrategyStore.getState();
      const mockStatus: OrchestratorStatus = {
        sessions: [],
        subscriptions: [],
        conflicts: [
          {
            symbol: "RELIANCE",
            strategies: ["strat-1", "strat-2"],
            timestamp: new Date().toISOString(),
          },
        ],
        active_sessions: 0,
        total_strategies: 2,
      };

      setOrchestratorStatus(mockStatus);

      const state = useStrategyStore.getState();
      expect(state.orchestratorStatus?.conflicts).toHaveLength(1);
    });
  });

  describe("integration scenarios", () => {
    it("should handle strategy deployment flow", () => {
      const { setStrategies, setOrchestratorStatus } = useStrategyStore.getState();

      // Initial state: strategies loaded
      setStrategies([
        { id: "strat-1", name: "EMA", status: "active" } as Strategy,
      ]);

      // Deploy strategy
      setStrategies([
        { id: "strat-1", name: "EMA", status: "deployed" } as Strategy,
      ]);

      // Update orchestrator status
      setOrchestratorStatus({
        sessions: [
          {
            session_id: "sess-1",
            strategy_id: "strat-1",
            status: "running",
            started_at: new Date().toISOString(),
          },
        ],
        subscriptions: [],
        conflicts: [],
        active_sessions: 1,
        total_strategies: 1,
      });

      const state = useStrategyStore.getState();
      expect(state.strategies[0].status).toBe("deployed");
      expect(state.orchestratorStatus?.active_sessions).toBe(1);
    });
  });
});
