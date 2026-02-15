/**
 * k6 Configuration - Environment and shared settings.
 */

// Environment configuration
export const config = {
  baseUrl: __ENV.K6_BASE_URL || 'http://localhost:8000',
  wsUrl: __ENV.K6_WS_URL || 'ws://localhost:8000/ws',

  // Auth credentials
  auth: {
    username: __ENV.K6_USERNAME || 'admin',
    password: __ENV.K6_PASSWORD || 'admin123',
    tradingPin: __ENV.K6_TRADING_PIN || '1234',
  },

  // Thresholds
  thresholds: {
    http_req_duration_p95: 500,  // 95th percentile < 500ms
    http_req_duration_p99: 1000, // 99th percentile < 1000ms
    http_req_failed_rate: 0.01, // Error rate < 1%
  },
};

// Common thresholds for all tests
export const defaultThresholds = {
  http_req_duration: ['p(95)<500', 'p(99)<1000'],
  http_req_failed: ['rate<0.01'],
  http_reqs: ['rate>100'],
};

// Symbols for trading tests
export const symbols = [
  'RELIANCE', 'TCS', 'INFY', 'HDFC', 'ICICIBANK',
  'SBIN', 'AXISBANK', 'HDFCBANK', 'KOTAKBANK', 'LT',
];

// Get random symbol
export function randomSymbol() {
  return symbols[Math.floor(Math.random() * symbols.length)];
}
