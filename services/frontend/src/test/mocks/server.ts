/**
 * MSW server setup for Vitest.
 *
 * This server intercepts network requests during tests and returns mocked responses.
 */
import { setupServer } from "msw/node";
import { handlers } from "./handlers";

export const server = setupServer(...handlers);

// Export for use in setup.ts
export { handlers };
