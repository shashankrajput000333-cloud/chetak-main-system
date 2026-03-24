import { setupServer } from "msw/node";
import { authHandlers } from "./handlers/auth";
import { dashboardHandlers } from "./handlers/dashboard";
import { strategiesHandlers } from "./handlers/strategies";
import { riskHandlers } from "./handlers/risk";
import { analyticsHandlers } from "./handlers/analytics";
import { journalHandlers } from "./handlers/journal";
import { alphaPyramidHandlers } from "./handlers/alpha-pyramid";

export const server = setupServer(
  ...authHandlers,
  ...dashboardHandlers,
  ...strategiesHandlers,
  ...riskHandlers,
  ...analyticsHandlers,
  ...journalHandlers,
  ...alphaPyramidHandlers,
);
