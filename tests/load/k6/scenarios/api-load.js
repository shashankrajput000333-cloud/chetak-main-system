/**
 * API Load Test - Normal expected load pattern.
 *
 * Usage:
 *   k6 run api-load.js
 *   k6 run api-load.js --out influxdb=http://localhost:8086/k6
 */
import http from 'k6/http';
import { check, sleep, group } from 'k6';
import { Rate, Trend } from 'k6/metrics';
import { config, randomSymbol } from '../lib/config.js';
import { ensureAuth } from '../lib/auth.js';

// Custom metrics
const errorRate = new Rate('errors');
const strategyListDuration = new Trend('strategy_list_duration');
const ordersListDuration = new Trend('orders_list_duration');

export const options = {
  stages: [
    { duration: '30s', target: 20 },   // Ramp up
    { duration: '3m', target: 100 },   // Steady state
    { duration: '30s', target: 100 },  // Hold
    { duration: '30s', target: 0 },    // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<500', 'p(99)<1000'],
    http_req_failed: ['rate<0.01'],
    errors: ['rate<0.05'],
    strategy_list_duration: ['p(95)<300'],
    orders_list_duration: ['p(95)<300'],
  },
  tags: { scenario: 'load' },
};

export default function () {
  const headers = ensureAuth();

  // Read-heavy workload (typical dashboard usage)
  group('Dashboard Polling', () => {
    // Orchestrator status (most polled endpoint)
    const orchRes = http.get(`${config.baseUrl}/api/v1/orchestrator/status`, {
      headers,
      tags: { name: 'orchestrator_status' },
    });
    errorRate.add(orchRes.status !== 200);
    check(orchRes, { 'orchestrator ok': (r) => r.status === 200 });

    // Strategies list
    const stratRes = http.get(`${config.baseUrl}/api/v1/strategies`, {
      headers,
      tags: { name: 'strategies_list' },
    });
    strategyListDuration.add(stratRes.timings.duration);
    errorRate.add(stratRes.status !== 200);
    check(stratRes, { 'strategies ok': (r) => r.status === 200 });
  });

  sleep(0.5);

  group('Trading Data', () => {
    // Orders list
    const ordersRes = http.get(`${config.baseUrl}/api/v1/trading/orders`, {
      headers,
      tags: { name: 'orders_list' },
    });
    ordersListDuration.add(ordersRes.timings.duration);
    errorRate.add(ordersRes.status !== 200);
    check(ordersRes, { 'orders ok': (r) => r.status === 200 });

    // Positions list
    const posRes = http.get(`${config.baseUrl}/api/v1/trading/positions`, {
      headers,
      tags: { name: 'positions_list' },
    });
    errorRate.add(posRes.status !== 200);
    check(posRes, { 'positions ok': (r) => r.status === 200 });
  });

  sleep(0.5);

  // Brokers status (less frequent)
  if (Math.random() < 0.3) {
    group('Broker Status', () => {
      const res = http.get(`${config.baseUrl}/api/v1/brokers`, {
        headers,
        tags: { name: 'brokers_list' },
      });
      errorRate.add(res.status !== 200);
      check(res, { 'brokers ok': (r) => r.status === 200 });
    });
  }

  sleep(1);
}
