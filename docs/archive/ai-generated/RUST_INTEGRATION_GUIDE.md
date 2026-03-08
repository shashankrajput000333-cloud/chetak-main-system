> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Rust Integration Guide

## Quick Start

### 1. Install Rust

```bash
# Install Rust
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Verify installation
rustc --version
cargo --version
```

### 2. Build Rust Engine

```bash
cd rust_engine
cargo build --release
```

### 3. Install Python Module

```bash
# Using maturin (recommended)
pip install maturin
maturin develop --release

# Or using setuptools
pip install -e .
```

### 4. Use in Python

```python
from hft_engine import OrderExecutionEngine

engine = OrderExecutionEngine(broker_url="https://api.zerodha.com")
result = engine.execute_order(order)
print(f"Executed in {result.latency_ms}ms")
```

## Architecture

### Python Layer (90%)
- Strategy development
- Backtesting
- API layer
- Data analysis
- Monitoring

### Rust Layer (10%)
- Order execution (< 1ms)
- Market data processing (< 100μs)
- Order matching (< 50μs)
- Risk validation (< 1ms)

## Integration via PyO3

PyO3 provides seamless Python-Rust interop:

```python
# Python code
from hft_engine import OrderExecutionEngine

engine = OrderExecutionEngine()
result = engine.execute_order(order)  # Calls Rust code
```

## Performance Benefits

| Component | Python | Rust | Improvement |
|-----------|--------|------|-------------|
| Order Execution | 10-50ms | < 1ms | 10-50x faster |
| Market Data | 1-10ms | < 100μs | 10-100x faster |
| Order Matching | 1-5ms | < 50μs | 20-100x faster |

## Development Workflow

1. **Develop in Python**: Fast iteration
2. **Profile**: Identify bottlenecks
3. **Implement in Rust**: Critical paths
4. **Integrate**: Via PyO3
5. **Test**: Both layers

## Testing

```bash
# Rust tests
cd rust_engine
cargo test

# Python tests
pytest tests/test_rust_integration.py
```

## Deployment

Rust components compile to native libraries (.so/.dll) and are loaded by Python at runtime.

## Troubleshooting

### Import Error
```bash
# Ensure Rust module is built
cd rust_engine
cargo build --release

# Install Python module
pip install -e .
```

### Performance Issues
- Profile with `cargo flamegraph`
- Check latency logs
- Verify Rust code is being used
