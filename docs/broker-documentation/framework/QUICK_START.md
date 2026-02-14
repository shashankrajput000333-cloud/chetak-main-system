# Quick Start Guide

## Installation

No installation needed! The framework is part of the documentation system.

## Basic Usage

### 1. Check Endpoint Documentation

```python
from framework import get_endpoint_docs

docs = get_endpoint_docs("fyers", "/api/v3/orders")
print(docs)
```

### 2. Get Method Signature

```python
from framework import suggest_signature

sig = suggest_signature("fyers", "/api/v3/orders", "POST")
print(sig)
```

### 3. Generate Code Template

```python
from framework import DevelopmentHelper
from pathlib import Path

helper = DevelopmentHelper(Path("docs/broker-documentation"))
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
print(template)
```

### 4. Validate Alignment

```bash
python framework/run_validation.py
```

## Common Workflows

### Before Implementing New Feature

```python
from framework import get_endpoint_docs, get_endpoint_params, suggest_signature

broker = "fyers"
endpoint = "/api/v3/orders"
method = "POST"

# 1. Read documentation
docs = get_endpoint_docs(broker, endpoint)
params = get_endpoint_params(broker, endpoint)

# 2. Get signature suggestion
sig = suggest_signature(broker, endpoint, method)

# 3. Use as template for implementation
```

### Validate Before Commit

```bash
# Run validation
python framework/run_validation.py

# Check specific broker
python framework/run_validation.py fyers
```

### Generate API Specifications

```python
from framework import SpecExtractor
from pathlib import Path

extractor = SpecExtractor("fyers")
specs = extractor.extract_from_endpoints_md(Path("fyers/ENDPOINTS.md"))
extractor.export_to_json(specs, Path("fyers_spec.json"))
```

## Integration

### VS Code

Add to `.vscode/settings.json`:
```json
{
  "python.analysis.extraPaths": [
    "docs/broker-documentation/framework"
  ]
}
```

### Pre-commit Hook

```bash
# .git/hooks/pre-commit
python docs/broker-documentation/framework/run_validation.py
```

### CI/CD

```yaml
- name: Validate Documentation Alignment
  run: |
    cd docs/broker-documentation/framework
    python run_validation.py
```

## Next Steps

- Read `README.md` for detailed documentation
- Check `USAGE_GUIDE.md` for advanced usage
- See `integration_examples.py` for code examples
- Review `ARCHITECTURE.md` for system design
