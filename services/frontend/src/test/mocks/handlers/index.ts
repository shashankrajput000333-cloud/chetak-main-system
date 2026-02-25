/**
 * Aggregates all MSW handlers for testing.
 */
import { authHandlers } from "./auth";
import { tradingHandlers } from "./trading";
import { strategiesHandlers, orchestratorHandlers } from "./strategies";
import { riskHandlers } from "./risk";
import { analyticsHandlers } from "./analytics";
import { mlHandlers } from "./ml";
import { chatHandlers } from "./chat";

export const handlers = [
  ...authHandlers,
  ...tradingHandlers,
  ...strategiesHandlers,
  ...orchestratorHandlers,
  ...riskHandlers,
  ...analyticsHandlers,
  ...mlHandlers,
  ...chatHandlers,
];

// Re-export individual handler groups for selective use
export { authHandlers } from "./auth";
export { tradingHandlers } from "./trading";
export { strategiesHandlers, orchestratorHandlers } from "./strategies";
export { riskHandlers } from "./risk";
export { analyticsHandlers } from "./analytics";
export { mlHandlers } from "./ml";
export { chatHandlers } from "./chat";

// Re-export test helpers
export { addMockToken, clearMockTokens } from "./auth";
export {
  setMockOrders,
  setMockPositions,
  resetTradingMocks,
  addMockPosition,
} from "./trading";
export { setMockStrategies, resetStrategiesMocks } from "./strategies";
export { resetChatMocks } from "./chat";
