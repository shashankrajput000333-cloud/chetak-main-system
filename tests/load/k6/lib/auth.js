/**
 * k6 Authentication Helper.
 */
import http from 'k6/http';
import { check, fail } from 'k6';
import { config } from './config.js';

// Cache for auth tokens per VU
const tokenCache = {};

/**
 * Login and get JWT token.
 * @param {string} username - Username
 * @param {string} password - Password
 * @returns {string} JWT token
 */
export function login(username = config.auth.username, password = config.auth.password) {
  const cacheKey = `${username}:${password}`;

  // Return cached token if available
  if (tokenCache[cacheKey]) {
    return tokenCache[cacheKey];
  }

  const url = `${config.baseUrl}/api/v1/auth/login`;
  const payload = JSON.stringify({ username, password });
  const params = {
    headers: { 'Content-Type': 'application/json' },
    tags: { name: 'login' },
  };

  const response = http.post(url, payload, params);

  const success = check(response, {
    'login successful': (r) => r.status === 200,
    'has access_token': (r) => r.json('access_token') !== undefined,
  });

  if (!success) {
    fail(`Login failed: ${response.status} - ${response.body}`);
  }

  const token = response.json('access_token');
  tokenCache[cacheKey] = token;

  return token;
}

/**
 * Get authorization headers.
 * @param {string} token - JWT token
 * @param {boolean} withPin - Include trading PIN
 * @returns {object} Headers object
 */
export function authHeaders(token, withPin = false) {
  const headers = {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`,
  };

  if (withPin) {
    headers['X-Trading-PIN'] = config.auth.tradingPin;
  }

  return headers;
}

/**
 * Ensure authenticated and return headers.
 * @param {boolean} withPin - Include trading PIN
 * @returns {object} Headers object
 */
export function ensureAuth(withPin = false) {
  const token = login();
  return authHeaders(token, withPin);
}
