# Documentation Alignment Framework

A comprehensive framework for maintaining alignment between broker API documentation and code implementation.

## Quick Start

### Analyze Alignment

```python
from framework import DocumentationAlignmentFramework
from pathlib import Path

# Initialize framework
base_dir = Path("docs/broker-documentation")
framework = DocumentationAlignmentFramework(base_dir)

# Analyze specific broker
report = framework.analyze_broker("fyers")
print(f"Coverage: {report.coverage * 100}%")
print(f"Compliance: {report.compliance_score}/100")

# Analyze all brokers
reports = framework.analyze_all()
print(framework.generate_report(reports))
```

### Use During Development

```python
from framework import DevelopmentHelper, get_endpoint_docs, suggest_signature

# Get endpoint documentation
docs = get_endpoint_docs("fyers", "/api/v3/orders")
print(docs)

# Get suggested method signature
sig = suggest_signature("fyers", "/api/v3/orders", "POST")
print(sig)

# Generate code template
helper = DevelopmentHelper(Path("docs/broker-documentation"))
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
print(template)
```

## Components

### 1. DocumentationAlignmentFramework
Main framework class that orchestrates alignment analysis.

**Usage:**
```python
framework = DocumentationAlignmentFramework(docs_dir)
report = framework.analyze_broker("fyers")
```

### 2. DevelopmentHelper
Helper functions for developers during coding.

**Usage:**
```python
helper = DevelopmentHelper(docs_dir)
params = helper.get_parameters_for_endpoint("fyers", "/api/v3/orders")
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
```

### 3. SpecExtractor
Extracts API specifications from documentation.

**Usage:**
```python
extractor = SpecExtractor("fyers")
specs = extractor.extract_from_endpoints_md(endpoints_file)
extractor.export_to_json(specs, output_file)
```

### 4. CodeValidator
Validates code against API specifications.

**Usage:**
```python
validator = CodeValidator(api_specs)
results = validator.validate_file(code_file)
```

## Integration Examples

### Pre-commit Hook

```python
# .git/hooks/pre-commit
#!/usr/bin/env python3
from framework import DocumentationAlignmentFramework
from pathlib import Path
import sys

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
reports = framework.analyze_all()

has_errors = False
for broker, report in reports.items():
    if report.status.value == "mismatch":
        print(f"ERROR: {broker} has alignment issues!")
        has_errors = True

if has_errors:
    sys.exit(1)
```

### IDE Integration

```python
# VS Code snippet or autocomplete
from framework import suggest_signature

# When typing method signature, IDE can suggest:
sig = suggest_signature("fyers", "/api/v3/orders", "POST")
# Returns: async def place_order(self, symbol: str, qty: int, type: int, ...):
```

### CI/CD Integration

```yaml
# .github/workflows/validate-docs.yml
name: Validate Documentation Alignment
on: [push, pull_request]

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Validate alignment
        run: |
          cd docs/broker-documentation/framework
          python doc_alignment_framework.py
```

## CLI Usage

### Analyze All Brokers
```bash
python framework/doc_alignment_framework.py
```

### Analyze Specific Broker
```bash
python framework/doc_alignment_framework.py fyers
```

### Extract Specifications
```python
from framework import SpecExtractor
from pathlib import Path

extractor = SpecExtractor("fyers")
specs = extractor.extract_from_endpoints_md(Path("fyers/ENDPOINTS.md"))
extractor.export_to_json(specs, Path("fyers_api_spec.json"))
```

## Framework Features

### 1. Automatic Endpoint Discovery
- Parses ENDPOINTS.md files
- Extracts endpoint definitions
- Identifies parameters and types

### 2. Code Analysis
- Analyzes broker implementation files
- Extracts method signatures
- Maps methods to endpoints

### 3. Alignment Validation
- Compares code with documentation
- Identifies gaps and mismatches
- Validates parameter usage

### 4. Development Assistance
- Provides endpoint information
- Suggests method signatures
- Generates code templates

### 5. Reporting
- Generates alignment reports
- Tracks compliance scores
- Provides actionable suggestions

## Best Practices

1. **Run Before Committing**: Use pre-commit hooks
2. **Check During Development**: Use DevelopmentHelper
3. **Regular Validation**: Run weekly alignment checks
4. **Update Documentation**: Keep docs updated with code changes
5. **Version Tracking**: Track API version changes

## Extension Points

### Adding New Validators

```python
class CustomValidator:
    def validate(self, endpoint, method):
        # Custom validation logic
        pass
```

### Adding New Extractors

```python
class CustomExtractor:
    def extract(self, source):
        # Extract from custom format
        pass
```

## Output Formats

- **JSON**: Machine-readable reports
- **Markdown**: Human-readable reports
- **OpenAPI**: Standard API specification format
- **YAML**: Configuration-friendly format

## Future Enhancements

- [ ] Real-time IDE integration
- [ ] Automated code generation
- [ ] API change detection
- [ ] Version migration helpers
- [ ] Test case generation
- [ ] Documentation auto-update
