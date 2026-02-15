/**
 * API Smoke Test - Quick validation of core endpoints.
 *
 * Usage:
 *   k6 run api-smoke.js
 *   k6 run api-smoke.js --env K6_BASE_URL=http://staging:8000
 */
import http from 'k6/http';
import { check, sleep, group } from 'k6';
import { config, defaultThresholds } from '../lib/config.js';
import { ensureAuth } from '../lib/auth.js';

export const options = {
  vus: 10,
  duration: '30s',
  thresholds: defaultThresholds,
  tags: { scenario: 'smoke' },
};

export default function () {
  const headers = ensureAuth();

  group('Health Check', () => {
    const res = http.get(`${config.baseUrl}/health`, { tags: { name: 'health' } });
    check(res, {
      'health status 200': (r) => r.status === 200,
    });
  });

  sleep(0.5);

  group('Strategies', () => {
    const res = http.get(`${config.baseUrl}/api/v1/strategies`, {
      headers,
      tags: { name: 'strategies_list' },
    });
    check(res, {
      'strategies status 200': (r) => r.status === 200,
      'strategies is array': (r) => Array.isArray(r.json()),
    });
  });

  sleep(0.5);

  group('Brokers', () => {
    const res = http.get(`${config.baseUrl}/api/v1/brokers`, {
      headers,
      tags: { name: 'brokers_list' },
    });
    check(res, {
      'brokers status 200': (r) => r.status === 200,
    });
  });

  sleep(0.5);

  group('Orchestrator Status', () => {
    const res = http.get(`${config.baseUrl}/api/v1/orchestrator/status`, {
      headers,
      tags: { name: 'orchestrator_status' },
    });
    check(res, {
      'orchestrator status 200': (r) => r.status === 200,
    });
  });

  sleep(0.5);

  group('Trading - Orders', () => {
    const res = http.get(`${config.baseUrl}/api/v1/trading/orders`, {
      headers,
      tags: { name: 'orders_list' },
    });
    check(res, {
      'orders status 200': (r) => r.status === 200,
    });
  });

  sleep(0.5);

  group('Trading - Positions', () => {
    const res = http.get(`${config.baseUrl}/api/v1/trading/positions`, {
      headers,
      tags: { name: 'positions_list' },
    });
    check(res, {
      'positions status 200': (r) => r.status === 200,
    });
  });

  sleep(1);
}
