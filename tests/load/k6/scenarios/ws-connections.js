/**
 * WebSocket Connections Test - Target 1000+ concurrent connections.
 *
 * Usage:
 *   k6 run ws-connections.js
 */
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import { Rate, Counter, Trend } from 'k6/metrics';
import { config, randomSymbol } from '../lib/config.js';
import { login } from '../lib/auth.js';

// Custom metrics
const wsConnectSuccess = new Rate('ws_connect_success');
const wsMessageCount = new Counter('ws_messages');
const wsConnectLatency = new Trend('ws_connect_latency');
const wsActiveConnections = new Counter('ws_active_connections');

export const options = {
  stages: [
    { duration: '30s', target: 200 },   // Ramp to 200
    { duration: '1m', target: 500 },    // Ramp to 500
    { duration: '2m', target: 1000 },   // Target: 1000 connections
    { duration: '2m', target: 1000 },   // Hold
    { duration: '30s', target: 0 },     // Ramp down
  ],
  thresholds: {
    ws_connect_success: ['rate>0.95'],
    ws_connect_latency: ['p(95)<2000'],
  },
  tags: { scenario: 'ws-connections' },
};

export default function () {
  const token = login();
  const wsUrl = `${config.wsUrl}?token=${token}`;

  const startTime = Date.now();

  const res = ws.connect(wsUrl, { tags: { name: 'ws_connect' } }, function (socket) {
    const connectLatency = Date.now() - startTime;
    wsConnectLatency.add(connectLatency);
    wsActiveConnections.add(1);

    socket.on('open', () => {
      // Subscribe to some symbols
      const symbols = [randomSymbol(), randomSymbol(), randomSymbol()];
      symbols.forEach(symbol => {
        socket.send(JSON.stringify({ type: 'subscribe', symbol }));
      });
    });

    socket.on('message', (data) => {
      wsMessageCount.add(1);
    });

    socket.on('error', (e) => {
      console.error('WebSocket error:', e);
    });

    // Keep connection alive for duration
    socket.setTimeout(() => {
      // Send heartbeat
      socket.send(JSON.stringify({ type: 'ping' }));
    }, 10000);

    // Stay connected for a while
    sleep(30);

    socket.close();
  });

  wsConnectSuccess.add(res && res.status === 101);

  check(res, {
    'WS connection successful': (r) => r && r.status === 101,
  });
}
