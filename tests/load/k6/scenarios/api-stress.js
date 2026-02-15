/**
 * API Stress Test - Find breaking point.
 *
 * Usage:
 *   k6 run api-stress.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Counter } from 'k6/metrics';
import { config } from '../lib/config.js';
import { ensureAuth } from '../lib/auth.js';

// Custom metrics
const errorRate = new Rate('errors');
const requestCount = new Counter('requests');

export const options = {
  stages: [
    { duration: '1m', target: 100 },   // Ramp to 100
    { duration: '2m', target: 200 },   // Ramp to 200
    { duration: '2m', target: 300 },   // Ramp to 300
    { duration: '2m', target: 400 },   // Ramp to 400
    { duration: '2m', target: 500 },   // Ramp to 500
    { duration: '1m', target: 0 },     // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<2000'],  // Relaxed for stress
    http_req_failed: ['rate<0.1'],       // Allow up to 10% errors
    errors: ['rate<0.15'],
  },
  tags: { scenario: 'stress' },
};

export default function () {
  const headers = ensureAuth();

  // Mix of endpoints
  const endpoints = [
    '/api/v1/orchestrator/status',
    '/api/v1/strategies',
    '/api/v1/trading/orders',
    '/api/v1/trading/positions',
    '/api/v1/brokers',
  ];

  const endpoint = endpoints[Math.floor(Math.random() * endpoints.length)];

  const res = http.get(`${config.baseUrl}${endpoint}`, {
    headers,
    tags: { name: endpoint.replace('/api/v1/', '') },
  });

  requestCount.add(1);
  errorRate.add(res.status !== 200);

  check(res, {
    'status is 200': (r) => r.status === 200,
    'response time < 2s': (r) => r.timings.duration < 2000,
  });

  sleep(0.1);
}
