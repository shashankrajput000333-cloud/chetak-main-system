# Configuration Guide

## Overview

Flexible configuration system supporting YAML, JSON, and environment variables with priority handling.

## Configuration Sources

Priority order:
1. **Environment Variables** (highest priority)
2. **YAML/JSON Files** (`backend/config/config.yaml` or `config.json`)
3. **Defaults** (lowest priority)

## Configuration Files

### YAML Format
```yaml
# backend/config/config.yaml
brokers:
  zerodha:
    enabled: true
    api_key: "your_key"
    api_secret: "your_secret"

database:
  url: "postgresql+asyncpg://user:pass@localhost:5432/trading_db"

redis:
  host: "localhost"
  port: 6379
```

### JSON Format
```json
{
  "brokers": {
    "zerodha": {
      "enabled": true,
      "api_key": "your_key"
    }
  }
}
```

### Environment Variables
```bash
ZERODHA_API_KEY=your_key
ZERODHA_API_SECRET=your_secret
DATABASE_URL=postgresql+asyncpg://...
```

## Configuration Sections

### Brokers
- `zerodha`, `fyers`, `shoonya`, `upstox` configurations
- API keys, secrets, access tokens
- Enable/disable brokers

### Database
- Connection URL
- Pool size
- Max overflow

### Redis
- Host and port
- Cache TTL

### Trading
- Default quantity
- Max position size
- Daily loss limits
- Position limits

### AWS
- Region
- Access keys
- S3 bucket
- ECS cluster/service names

### Telegram
- Bot token
- Chat ID
- Notification settings

## Environment Detection

The system automatically detects environment:
- **Local**: Development machine
- **Docker**: Docker container
- **AWS**: AWS ECS/EKS

## Best Practices

1. **Never commit secrets**: Use `.env` or environment variables
2. **Use config files**: For non-sensitive settings
3. **Environment-specific**: Different configs for dev/staging/prod
4. **Validate config**: System validates on startup

---

See `backend/config/config.yaml.example` for complete example.
