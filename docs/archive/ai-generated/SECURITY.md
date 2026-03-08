> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Security Implementation Guide

## Overview
This document outlines the comprehensive security measures implemented in the HFT Trading System.

**Last Updated**: 2026-02-16
**Status**: ✅ Production-Ready (HTTPS configuration included)

## Critical Security Fixes Applied

### Token Validation Fix (2026-01-18)
**Issue**: Token validation was failing - tokens created but validation returned None
**Root Cause**: `python-jose` library requires `sub` (subject) claim to be a **string**, not integer
**Fix**:
- Convert `sub` to string when creating tokens
- Convert `sub` back to int when querying database
- Verified: Token creation → Decoding → Validation now works correctly ✅

**Update (2026-02-14):** Codebase migrated from python-jose to PyJWT[crypto]>=2.8.0, resolving this issue permanently.

## Authentication Security

### PIN-Based Authentication
- **Single User Mode**: PIN authentication for single admin user
- **Bcrypt Hashing**: PINs stored as bcrypt hashes (72-byte limit handled)
- **Auto-Sync**: PIN automatically syncs with environment variable on startup
- **Rate Limiting**: Maximum 5 failed attempts, 5-minute lockout
- **Brute Force Protection**: IP-based rate limiting

### JWT Token Security
- **Algorithm**: HS256 (HMAC-SHA256)
- **Library**: PyJWT[crypto]>=2.8.0 (replaces deprecated python-jose)
- **Access Token**: 15-minute expiration
- **Refresh Token**: 7-day expiration with JTI (JWT ID) for revocation
- **Token Type**: Explicit type checking (access/refresh)
- **Issued At**: Timestamp included for token age tracking
- **Secure Storage**: Tokens stored in localStorage (consider HttpOnly cookies for production)

## Rate Limiting

### Login Attempt Limits
- **Maximum Attempts**: 5 failed attempts
- **Lockout Duration**: 5 minutes
- **Rate Limit Window**: 60 seconds
- **Max Requests**: 10 requests per window

### Implementation
- In-memory storage (use Redis in production)
- IP-based tracking
- Automatic cleanup of old attempts
- Clear attempts on successful login

## Input Validation

### Security Checks
- **Length Limits**: Maximum input length validation
- **SQL Injection**: Pattern detection for dangerous SQL patterns via frozenset allowlists
- **XSS Prevention**: Input sanitization
- **Type Validation**: Strict type checking

### Validated Inputs
- Username: Max 100 characters
- PIN: Max 10 characters (4 digits expected)
- All form inputs validated before processing

## Security Headers

### HTTP Headers
- **X-Content-Type-Options**: nosniff
- **X-Frame-Options**: DENY
- **X-XSS-Protection**: 1; mode=block
- **Referrer-Policy**: strict-origin-when-cross-origin
- **Strict-Transport-Security**: max-age=31536000; includeSubDomains (HTTPS only)
- **Content-Security-Policy**: Restrictive CSP policy
- **Permissions-Policy**: Disable geolocation, microphone, camera

## HTTPS Configuration

### SSL/TLS Settings
- **Protocols**: TLSv1.2, TLSv1.3
- **Ciphers**: HIGH security ciphers only
- **Session Cache**: 10 minutes
- **Session Timeout**: 10 minutes
- **HTTP to HTTPS Redirect**: Automatic redirect

### Certificate Management
- Use Let's Encrypt for production
- Store certificates in `/etc/nginx/ssl/`
- Auto-renewal recommended

## Network Security

### Docker Network Isolation
- Services communicate via internal Docker network
- No direct external access to backend
- Nginx as reverse proxy
- All Dockerfiles run as `appuser` (Python services) or `nginx` (frontend). No containers run as root.

### Firewall Recommendations
- Only expose ports 80 (HTTP) and 443 (HTTPS)
- Block direct access to backend port (8000)
- Use cloud provider security groups

## Database Security

### Connection Security
- **Connection Pooling**: Limited pool size
- **Encrypted Connections**: Use SSL for database connections in production
- **Credential Management**: Environment variables, never hardcoded

### Data Protection
- **Password Hashing**: Bcrypt with salt
- **Sensitive Data**: Encrypt sensitive fields
- **Backup Encryption**: Encrypt database backups
- **Audit Logging**: Comprehensive audit_log table with append-only trigger for SEBI compliance
  - Tracks: action, username, ip_address, resource_type, resource_id, old_value, new_value, result, request_id
  - Append-only enforced by database trigger
  - SQL injection prevention via frozenset allowlists in repositories

## API Security

### Request Validation
- **Pydantic Models**: All inputs validated
- **Type Checking**: Strict type validation
- **Length Limits**: Maximum length enforcement

### Error Handling
- **Generic Errors**: Don't expose internal details
- **Logging**: Detailed logging without exposing secrets
- **Rate Limiting**: Per-endpoint rate limits

## Frontend Security

### Token Management
- **Storage**: localStorage (consider HttpOnly cookies)
- **Expiration**: Automatic token refresh
- **Logout**: Clear tokens on logout

### XSS Prevention
- **React Escaping**: Automatic XSS protection
- **CSP Headers**: Content Security Policy
- **Input Sanitization**: Validate all user inputs

## Monitoring & Logging

### Security Events Logged
- Failed login attempts
- Rate limit violations
- Token validation failures
- Suspicious input patterns
- Account lockouts

### Log Retention
- Store logs securely
- Rotate logs regularly
- Monitor for anomalies

## Best Practices

### Development
1. Never commit secrets to git
2. Use environment variables for all secrets
3. Validate all inputs
4. Use HTTPS in production
5. Regular security audits

### Production
1. Use strong SECRET_KEY (generate with `openssl rand -hex 32`)
2. Enable HTTPS with valid certificates
3. Use Redis for rate limiting (not in-memory)
4. Implement token blacklisting for logout
5. Regular security updates
6. Monitor failed login attempts
7. Use WAF (Web Application Firewall) if available

## Compliance

### Security Standards
- OWASP Top 10 compliance
- CORS properly configured
- CSRF protection (via SameSite cookies)
- Secure password storage (bcrypt)

### Audit Checklist
- [ ] All secrets in environment variables
- [ ] HTTPS enabled in production
- [ ] Rate limiting active
- [ ] Input validation on all endpoints
- [ ] Security headers configured
- [ ] Logging enabled
- [ ] Database connections encrypted
- [ ] Regular security updates
- [ ] Backup encryption enabled
- [ ] Monitoring and alerting configured

## Incident Response

### Security Incident Procedure
1. **Detect**: Monitor logs for anomalies
2. **Contain**: Block suspicious IPs, revoke tokens
3. **Investigate**: Review logs, identify attack vector
4. **Remediate**: Fix vulnerabilities, update security
5. **Document**: Record incident and response
6. **Notify**: Inform stakeholders if required

## References

- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [FastAPI Security](https://fastapi.tiangolo.com/tutorial/security/)
- [JWT Best Practices](https://datatracker.ietf.org/doc/html/rfc8725)
- [Nginx Security](https://nginx.org/en/docs/http/ngx_http_core_module.html)
