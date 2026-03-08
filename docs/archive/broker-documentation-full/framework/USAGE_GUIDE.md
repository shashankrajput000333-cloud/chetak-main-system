# Documentation Alignment Framework - Usage Guide

## Overview

This framework helps maintain alignment between broker API documentation and code implementation during development.

## Quick Reference

### During Development

#### 1. Check Endpoint Documentation

```python
from framework import get_endpoint_docs, get_endpoint_params

# Get endpoint description
docs = get_endpoint_docs("fyers", "/api/v3/orders")
print(docs)

# Get parameters
params = get_endpoint_params("fyers", "/api/v3/orders")
for param in params:
    print(f"{param['name']}: {param['description']}")
```

#### 2. Get Method Signature Suggestion

```python
from framework import suggest_signature

# Get suggested signature
sig = suggest_signature("fyers", "/api/v3/orders", "POST")
print(sig)
# Output: async def place_order(self, symbol: str, qty: int, type: int, ...):
```

#### 3. Generate Code Template

```python
from framework import DevelopmentHelper
from pathlib import Path

helper = DevelopmentHelper(Path("docs/broker-documentation"))
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
print(template)
```

### Validation

#### Run Alignment Check

```bash
# Check all brokers
python framework/run_validation.py

# Check specific broker
python framework/run_validation.py fyers
```

#### Programmatic Validation

```python
from framework import DocumentationAlignmentFramework
from pathlib import Path

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")

print(f"Status: {report.status.value}")
print(f"Coverage: {report.coverage * 100}%")
print(f"Compliance: {report.compliance_score}/100")

for issue in report.issues:
    print(f"[{issue.severity}] {issue.message}")
    if issue.suggestion:
        print(f"  → {issue.suggestion}")
```

## Integration Examples

### VS Code Snippet

```json
{
  "Fyers Place Order": {
    "prefix": "fyers-order",
    "body": [
      "from framework import suggest_signature",
      "sig = suggest_signature('fyers', '/api/v3/orders', 'POST')",
      "${1:// Use sig as template}"
    ]
  }
}
```

### Pre-commit Hook

```python
#!/usr/bin/env python3
# .git/hooks/pre-commit
import sys
from pathlib import Path
from framework import DocumentationAlignmentFramework

docs_dir = Path(__file__).parent.parent.parent / "docs" / "broker-documentation"
framework = DocumentationAlignmentFramework(docs_dir)

# Check only changed brokers (simplified)
reports = framework.analyze_all()
errors = [b for b, r in reports.items() if r.status.value == "mismatch"]

if errors:
    print("Documentation alignment issues found:")
    for broker in errors:
        print(f"  - {broker}")
    sys.exit(1)
```

### IDE Autocomplete Helper

```python
# Add to your IDE's Python path or import in your code
from framework.development_helper import DevelopmentHelper

helper = DevelopmentHelper(Path("docs/broker-documentation"))

# In your broker implementation:
# Type: helper.get_endpoint_info("fyers", "/api/v3/orders")
# IDE will show autocomplete with endpoint information
```

## Workflow Integration

### Before Coding

1. **Check Documentation**:
   ```python
   docs = get_endpoint_docs("fyers", "/api/v3/orders")
   params = get_endpoint_params("fyers", "/api/v3/orders")
   ```

2. **Get Signature**:
   ```python
   sig = suggest_signature("fyers", "/api/v3/orders", "POST")
   ```

3. **Generate Template**:
   ```python
   template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
   ```

### While Coding

1. **Validate Parameters**: Use `get_endpoint_params()` to ensure correct parameters
2. **Check Types**: Verify parameter types match documentation
3. **Verify Endpoint**: Ensure API call matches documented endpoint

### After Coding

1. **Run Validation**:
   ```bash
   python framework/run_validation.py fyers
   ```

2. **Fix Issues**: Address any alignment issues reported
3. **Update Docs**: If implementation differs, update documentation

## Best Practices

1. **Always Check Docs First**: Before implementing, check endpoint documentation
2. **Use Templates**: Generate code templates from documentation
3. **Validate Regularly**: Run validation before committing
4. **Keep Docs Updated**: Update documentation when APIs change
5. **Track Versions**: Monitor API version changes

## Advanced Usage

### Custom Validators

```python
from framework import CodeValidator, APISpecification

class CustomValidator(CodeValidator):
    def validate_custom_rule(self, method, spec):
        # Add custom validation logic
        pass
```

### Export Specifications

```python
from framework import SpecExtractor
from pathlib import Path

extractor = SpecExtractor("fyers")
specs = extractor.extract_from_endpoints_md(Path("fyers/ENDPOINTS.md"))
extractor.export_to_json(specs, Path("fyers_spec.json"))
extractor.export_to_openapi(specs, Path("fyers_openapi.yaml"))
```

### Continuous Monitoring

```python
# Set up monitoring script
from framework import DocumentationAlignmentFramework
import time

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))

while True:
    reports = framework.analyze_all()
    for broker, report in reports.items():
        if report.compliance_score < 80:
            print(f"ALERT: {broker} compliance below 80%")
    time.sleep(3600)  # Check hourly
```

## Troubleshooting

### No Endpoints Found
- Check ENDPOINTS.md file exists
- Verify file format matches expected pattern
- Check broker name matches directory name

### Validation Errors
- Ensure code file exists
- Check Python syntax is valid
- Verify method names match patterns

### Import Errors
- Ensure framework directory is in Python path
- Check all dependencies are installed
- Verify __init__.py exists

## Future Enhancements

- Real-time IDE integration
- Automated code generation
- API change detection
- Version migration helpers
- Test case generation
