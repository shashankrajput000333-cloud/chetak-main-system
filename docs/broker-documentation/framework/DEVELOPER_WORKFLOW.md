# Developer Workflow Integration

## Overview

This guide shows how to integrate the documentation alignment framework into your daily development workflow.

## Workflow Stages

### Stage 1: Planning (Before Coding)

**Goal**: Understand API requirements from documentation

```python
from framework import DevelopmentHelper, get_endpoint_docs, get_endpoint_params
from pathlib import Path

helper = DevelopmentHelper(Path("docs/broker-documentation"))

# Step 1: Get endpoint information
broker = "fyers"
endpoint = "/api/v3/orders"
method = "POST"

docs = get_endpoint_docs(broker, endpoint)
print(f"Documentation: {docs}")

# Step 2: Get all parameters
params = get_endpoint_params(broker, endpoint)
print("\nParameters:")
for param in params:
    required = "✓" if param['required'] else "○"
    print(f"  {required} {param['name']}: {param['description']}")

# Step 3: Review examples (if available)
# Check github-repo for code examples
```

### Stage 2: Implementation (During Coding)

**Goal**: Write code aligned with documentation

```python
from framework import suggest_signature, DevelopmentHelper
from pathlib import Path

helper = DevelopmentHelper(Path("docs/broker-documentation"))

# Step 1: Get suggested method signature
sig = suggest_signature(broker, endpoint, method)
print(f"Suggested signature:\n{sig}")

# Step 2: Generate code template
template = helper.generate_code_template(broker, endpoint, method)
print(f"\nCode template:\n{template}")

# Step 3: Use template as starting point
# Copy template and fill in implementation
```

**Example Implementation**:
```python
# Use the template and implement
async def place_order(self, symbol: str, qty: int, type: int, ...):
    """
    Place order
    Endpoint: POST /api/v3/orders
    Documentation: Place single order
    """
    # Implementation using template as guide
    pass
```

### Stage 3: Validation (After Coding)

**Goal**: Ensure code matches documentation

```python
from framework import DocumentationAlignmentFramework
from pathlib import Path

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))

# Validate specific broker
report = framework.analyze_broker("fyers")

print(f"Status: {report.status.value}")
print(f"Coverage: {report.coverage * 100}%")
print(f"Compliance: {report.compliance_score}/100")

# Review issues
for issue in report.issues:
    if issue.severity == "error":
        print(f"ERROR: {issue.message}")
        print(f"  Location: {issue.code_location}")
        print(f"  Fix: {issue.suggestion}")
```

### Stage 4: Pre-Commit (Before Committing)

**Goal**: Catch alignment issues before commit

```bash
# Run validation
python docs/broker-documentation/framework/run_validation.py

# Or integrate into git hook
# .git/hooks/pre-commit
#!/bin/bash
python docs/broker-documentation/framework/run_validation.py || exit 1
```

## IDE Integration

### VS Code

#### 1. Add to Python Path

`.vscode/settings.json`:
```json
{
  "python.analysis.extraPaths": [
    "${workspaceFolder}/docs/broker-documentation/framework"
  ],
  "python.autoComplete.extraPaths": [
    "${workspaceFolder}/docs/broker-documentation/framework"
  ]
}
```

#### 2. Create Snippets

`.vscode/python.code-snippets`:
```json
{
  "Fyers Endpoint": {
    "prefix": "fyers-endpoint",
    "body": [
      "from framework import get_endpoint_docs, suggest_signature",
      "",
      "broker = 'fyers'",
      "endpoint = '${1:/api/v3/orders}'",
      "method = '${2|GET,POST,PUT,DELETE|}'",
      "",
      "docs = get_endpoint_docs(broker, endpoint)",
      "sig = suggest_signature(broker, endpoint, method)",
      "",
      "${3:// Implementation}"
    ]
  }
}
```

#### 3. Task for Validation

`.vscode/tasks.json`:
```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "Validate Documentation Alignment",
      "type": "shell",
      "command": "python",
      "args": [
        "docs/broker-documentation/framework/run_validation.py"
      ],
      "problemMatcher": []
    }
  ]
}
```

### PyCharm

#### 1. Add Framework to Project

1. File → Settings → Project → Python Interpreter
2. Add path: `docs/broker-documentation/framework`
3. Mark as Sources Root

#### 2. Create Live Template

1. Settings → Editor → Live Templates
2. Create template:
   - Abbreviation: `fyers-endpoint`
   - Template text:
   ```python
   from framework import get_endpoint_docs, suggest_signature
   
   broker = 'fyers'
   endpoint = '$ENDPOINT$'
   method = '$METHOD$'
   
   docs = get_endpoint_docs(broker, endpoint)
   sig = suggest_signature(broker, endpoint, method)
   ```

## Automated Workflows

### Pre-commit Hook

`.git/hooks/pre-commit`:
```python
#!/usr/bin/env python3
import sys
from pathlib import Path
from framework import DocumentationAlignmentFramework

docs_dir = Path(__file__).parent.parent.parent / "docs" / "broker-documentation"
framework = DocumentationAlignmentFramework(docs_dir)

# Get changed files (simplified - check all brokers)
reports = framework.analyze_all()

errors = []
for broker, report in reports.items():
    if report.status.value == "mismatch" and report.compliance_score < 80:
        errors.append(broker)
        print(f"⚠ {broker}: Compliance {report.compliance_score:.1f}%")

if errors:
    print("\n❌ Documentation alignment issues found!")
    print("Fix issues or run: python docs/broker-documentation/framework/run_validation.py")
    sys.exit(1)

print("✓ Documentation alignment check passed")
```

### GitHub Actions

`.github/workflows/validate-docs.yml`:
```yaml
name: Validate Documentation Alignment

on:
  pull_request:
    paths:
      - 'backend/app/brokers/**'
      - 'docs/broker-documentation/**'

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      
      - name: Validate alignment
        run: |
          cd docs/broker-documentation/framework
          python run_validation.py
      
      - name: Upload report
        if: always()
        uses: actions/upload-artifact@v2
        with:
          name: alignment-report
          path: alignment_report.json
```

## Daily Usage Examples

### Example 1: Implementing New Endpoint

```python
# 1. Check documentation
from framework import get_endpoint_docs, suggest_signature

endpoint = "/api/v3/positions"
docs = get_endpoint_docs("fyers", endpoint)
sig = suggest_signature("fyers", endpoint, "GET")

# 2. Use signature as template
# Copy sig and implement

# 3. Validate after implementation
from framework import DocumentationAlignmentFramework
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```

### Example 2: Updating Existing Method

```python
# 1. Check current implementation vs docs
from framework import DocumentationAlignmentFramework

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")

# 2. Find issues for specific method
for issue in report.issues:
    if "place_order" in issue.code_location:
        print(f"Issue: {issue.message}")
        print(f"Fix: {issue.suggestion}")

# 3. Update code based on suggestions
```

### Example 3: Adding New Broker

```python
# 1. Download documentation
# Use download_docs.py

# 2. Extract specifications
from framework import SpecExtractor
extractor = SpecExtractor("new_broker")
specs = extractor.extract_from_endpoints_md(Path("new_broker/ENDPOINTS.md"))

# 3. Generate code templates
from framework import DevelopmentHelper
helper = DevelopmentHelper(Path("docs/broker-documentation"))
for spec in specs:
    template = helper.generate_code_template(
        "new_broker", 
        spec.endpoint, 
        spec.method
    )
    print(template)
```

## Best Practices

1. **Always Check Docs First**: Before coding, check endpoint documentation
2. **Use Templates**: Generate templates from docs, don't code from scratch
3. **Validate Regularly**: Run validation during development, not just before commit
4. **Fix Issues Early**: Address alignment issues as you code
5. **Update Docs**: If implementation differs, update documentation
6. **Track Versions**: Monitor API version changes

## Troubleshooting

### Framework Not Found
- Add framework directory to Python path
- Check `__init__.py` exists
- Verify imports work

### Endpoints Not Found
- Check ENDPOINTS.md format
- Verify endpoint path matches exactly
- Check broker name matches directory

### Validation Errors
- Ensure code file exists
- Check Python syntax
- Verify method names match patterns

## Quick Reference

```python
# Import framework
from framework import (
    DocumentationAlignmentFramework,
    DevelopmentHelper,
    get_endpoint_docs,
    get_endpoint_params,
    suggest_signature
)

# Quick lookups
docs = get_endpoint_docs("fyers", "/api/v3/orders")
params = get_endpoint_params("fyers", "/api/v3/orders")
sig = suggest_signature("fyers", "/api/v3/orders", "POST")

# Full analysis
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```
