/**
 * Strategy Engine Benchmark - Measures tick processing throughput via gRPC proxy.
 *
 * Since k6 cannot directly test the internal tick loop, this test measures
 * the strategy engine's HTTP status and Prometheus metrics endpoints under load
 * while the engine processes ticks. Pair with the Python tick generator below.
 *
 * Usage:
 *   k6 run strategy-engine-bench.js
 *   k6 run strategy-engine-bench.js --env K6_ENGINE_URL=http://localhost:8002
 */
import http from 'k6/http';
import { check, sleep, group } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';

const engineUrl = __ENV.K6_ENGINE_URL || 'http://localhost:8002';

// Custom metrics
const metricsLatency = new Trend('metrics_scrape_latency');
const healthLatency = new Trend('health_check_latency');
const errorRate = new Rate('errors');
const metricsScraped = new Counter('metrics_scraped');

export const options = {
  scenarios: {
    // Scenario 1: Continuous health polling (simulates Prometheus / monitoring)
    health_polling: {
      executor: 'constant-arrival-rate',
      rate: 10,            // 10 health checks/sec
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 5,
      maxVUs: 10,
      exec: 'healthCheck',
      tags: { group: 'health' },
    },
    // Scenario 2: Prometheus scrape simulation (every 15s, 4 scrapers)
    metrics_scrape: {
      executor: 'constant-arrival-rate',
      rate: 4,             // 4 scrapes/sec (simulating multiple Prometheus instances)
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 2,
      maxVUs: 5,
      exec: 'metricsScrape',
      tags: { group: 'metrics' },
    },
  },
  thresholds: {
    health_check_latency: ['p(95)<100', 'p(99)<200'],
    metrics_scrape_latency: ['p(95)<500', 'p(99)<1000'],
    errors: ['rate<0.01'],
  },
  tags: { scenario: 'strategy-engine-bench' },
};

export function healthCheck() {
  const res = http.get(`${engineUrl}/health`, {
    tags: { name: 'engine_health' },
  });
  healthLatency.add(res.timings.duration);
  errorRate.add(res.status !== 200);
  check(res, {
    'engine healthy': (r) => r.status === 200,
    'response < 100ms': (r) => r.timings.duration < 100,
  });
}

export function metricsScrape() {
  const res = http.get(`${engineUrl}/metrics`, {
    tags: { name: 'engine_metrics' },
  });
  metricsLatency.add(res.timings.duration);
  metricsScraped.add(1);
  errorRate.add(res.status !== 200);

  check(res, {
    'metrics available': (r) => r.status === 200,
    'has tick counter': (r) => r.body.includes('ticks_received'),
    'has strategy eval': (r) => r.body.includes('strategy_eval_latency'),
    'response < 500ms': (r) => r.timings.duration < 500,
  });
}
