/**
 * OMS Throughput Test - Target 1000+ orders/sec.
 *
 * Usage:
 *   k6 run oms-throughput.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Counter, Trend } from 'k6/metrics';
import { config, randomSymbol } from '../lib/config.js';
import { ensureAuth } from '../lib/auth.js';

// Custom metrics
const orderSuccessRate = new Rate('order_success_rate');
const ordersPlaced = new Counter('orders_placed');
const orderLatency = new Trend('order_latency');

export const options = {
  scenarios: {
    order_throughput: {
      executor: 'constant-arrival-rate',
      rate: 1000,           // 1000 iterations per timeUnit
      timeUnit: '1s',       // per second
      duration: '2m',
      preAllocatedVUs: 100,
      maxVUs: 200,
    },
  },
  thresholds: {
    order_success_rate: ['rate>0.95'],
    order_latency: ['p(95)<500', 'p(99)<1000'],
    orders_placed: ['count>100000'],  // At least 100k orders in 2 min
  },
  tags: { scenario: 'oms-throughput' },
};

export default function () {
  const headers = ensureAuth(true);  // Include trading PIN

  const order = {
    symbol: randomSymbol(),
    side: Math.random() < 0.5 ? 'buy' : 'sell',
    quantity: Math.floor(Math.random() * 100) + 10,
    order_type: 'market',
  };

  const startTime = Date.now();
  const res = http.post(
    `${config.baseUrl}/api/v1/trading/orders`,
    JSON.stringify(order),
    { headers, tags: { name: 'place_order' } }
  );
  const duration = Date.now() - startTime;

  orderLatency.add(duration);
  ordersPlaced.add(1);
  orderSuccessRate.add(res.status === 201);

  check(res, {
    'order created': (r) => r.status === 201,
    'has order id': (r) => r.json('id') !== undefined,
    'latency < 500ms': () => duration < 500,
  });

  // Minimal sleep to maximize throughput
  sleep(0.01);
}
