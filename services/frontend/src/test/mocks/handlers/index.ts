/**
 * Aggregates all MSW handlers for testing.
 */
import { authHandlers } from "./auth";
import { tradingHandlers } from "./trading";
import { strategiesHandlers, orchestratorHandlers } from "./strategies";

export const handlers = [
  ...authHandlers,
  ...tradingHandlers,
  ...strategiesHandlers,
  ...orchestratorHandlers,
];

// Re-export individual handler groups for selective use
export { authHandlers } from "./auth";
export { tradingHandlers } from "./trading";
export { strategiesHandlers, orchestratorHandlers } from "./strategies";

// Re-export test helpers
export { addMockToken, clearMockTokens } from "./auth";
export {
  setMockOrders,
  setMockPositions,
  resetTradingMocks,
  addMockPosition,
} from "./trading";
export { setMockStrategies, resetStrategiesMocks } from "./strategies";
