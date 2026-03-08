# Broker API Documentation Alignment - Implementation Guide

## Overview

This guide explains how to use the documentation alignment framework during broker API implementation to ensure code stays synchronized with official documentation.

## Framework Components

### 1. Documentation System
- **Location**: `docs/broker-documentation/`
- **Purpose**: Stores and tracks all broker API documentation
- **Update**: Run `python download_docs.py` weekly

### 2. Alignment Framework
- **Location**: `docs/broker-documentation/framework/`
- **Purpose**: Validates code against documentation
- **Usage**: Integrated into development workflow

## Implementation Workflow

### Phase 1: Research (Before Coding)

```python
from framework import get_endpoint_docs, get_endpoint_params

# Step 1: Understand the endpoint
broker = "fyers"
endpoint = "/api/v3/orders"
docs = get_endpoint_docs(broker, endpoint)
print(f"What it does: {docs}")

# Step 2: Get all parameters
params = get_endpoint_params(broker, endpoint)
for param in params:
    print(f"  {param['name']}: {param['description']}")
```

**Action Items**:
- [ ] Read endpoint documentation
- [ ] Understand all parameters
- [ ] Check code examples in `github-repo/`
- [ ] Review existing implementation patterns

### Phase 2: Design (Planning)

```python
from framework import suggest_signature, DevelopmentHelper
from pathlib import Path

helper = DevelopmentHelper(Path("docs/broker-documentation"))

# Get suggested method signature
sig = suggest_signature(broker, endpoint, "POST")
print(f"Suggested signature:\n{sig}")

# Generate code template
template = helper.generate_code_template(broker, endpoint, "POST")
print(f"\nTemplate:\n{template}")
```

**Action Items**:
- [ ] Review suggested signature
- [ ] Plan method implementation
- [ ] Identify required imports
- [ ] Plan error handling

### Phase 3: Implementation (Coding)

```python
# Use template as starting point
# Copy from template and implement

async def place_order(self, symbol: str, qty: int, type: int, ...):
    """
    Place order
    Endpoint: POST /api/v3/orders
    Documentation: Place single order
    """
    # Implementation using template structure
    # Reference: docs/broker-documentation/fyers/ENDPOINTS.md
    pass
```

**Best Practices**:
- Use template structure
- Reference documentation in docstring
- Match parameter names with documentation
- Follow existing code patterns

### Phase 4: Validation (After Coding)

```python
from framework import DocumentationAlignmentFramework
from pathlib import Path

framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")

print(f"Status: {report.status.value}")
print(f"Coverage: {report.coverage * 100}%")
print(f"Compliance: {report.compliance_score}/100")

# Review issues
for issue in report.issues:
    if "place_order" in issue.code_location or "place_order" in issue.message:
        print(f"[{issue.severity}] {issue.message}")
        if issue.suggestion:
            print(f"  → {issue.suggestion}")
```

**Action Items**:
- [ ] Run validation
- [ ] Review all issues
- [ ] Fix critical issues
- [ ] Update documentation if needed

### Phase 5: Integration (Before Commit)

```bash
# Run validation
python docs/broker-documentation/framework/cli.py check --broker fyers

# Or use the validation script
python docs/broker-documentation/framework/run_validation.py
```

**Action Items**:
- [ ] Ensure compliance > 80%
- [ ] Fix all critical issues
- [ ] Update documentation if implementation differs
- [ ] Commit with confidence

## Framework Integration

### IDE Setup

#### VS Code

1. **Add to settings.json**:
```json
{
  "python.analysis.extraPaths": [
    "${workspaceFolder}/docs/broker-documentation/framework"
  ]
}
```

2. **Create snippet** (`.vscode/python.code-snippets`):
```json
{
  "Broker Endpoint": {
    "prefix": "broker-endpoint",
    "body": [
      "from framework import get_endpoint_docs, suggest_signature",
      "",
      "broker = '${1:fyers}'",
      "endpoint = '${2:/api/v3/orders}'",
      "method = '${3|GET,POST,PUT,DELETE|}'",
      "",
      "docs = get_endpoint_docs(broker, endpoint)",
      "sig = suggest_signature(broker, endpoint, method)",
      "",
      "${4:// Implementation}"
    ]
  }
}
```

### Pre-commit Hook

Create `.git/hooks/pre-commit`:
```python
#!/usr/bin/env python3
import sys
from pathlib import Path

# Add framework to path
framework_dir = Path(__file__).parent.parent / "docs" / "broker-documentation" / "framework"
sys.path.insert(0, str(framework_dir))

from doc_alignment_framework import DocumentationAlignmentFramework

docs_dir = Path(__file__).parent.parent / "docs" / "broker-documentation"
framework = DocumentationAlignmentFramework(docs_dir)

reports = framework.analyze_all()
errors = [b for b, r in reports.items() if r.compliance_score < 80]

if errors:
    print("Documentation alignment issues:")
    for broker in errors:
        print(f"  - {broker}: {reports[broker].compliance_score:.1f}%")
    sys.exit(1)

print("✓ Documentation alignment check passed")
```

### CI/CD Integration

Add to `.github/workflows/ci.yml`:
```yaml
- name: Validate Documentation Alignment
  run: |
    cd docs/broker-documentation/framework
    python cli.py check
```

## Common Scenarios

### Scenario 1: Implementing New Endpoint

```python
# 1. Check docs
from framework import get_endpoint_docs, suggest_signature

endpoint = "/api/v3/positions"
docs = get_endpoint_docs("fyers", endpoint)
sig = suggest_signature("fyers", endpoint, "GET")

# 2. Use signature
# Copy sig and implement

# 3. Validate
from framework import DocumentationAlignmentFramework
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```

### Scenario 2: Updating Existing Method

```python
# 1. Check current alignment
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")

# 2. Find issues for method
for issue in report.issues:
    if "modify_order" in issue.code_location:
        print(f"Issue: {issue.message}")
        print(f"Fix: {issue.suggestion}")

# 3. Update code based on suggestions
```

### Scenario 3: API Version Update

```python
# 1. Check version in docs
from framework import DocumentationParser
parser = DocumentationParser("fyers", Path("docs/broker-documentation/fyers"))
info = parser.parse_summary_file(Path("docs/broker-documentation/fyers/SUMMARY.md"))
print(f"Current API version: {info.get('api_version')}")

# 2. Update documentation
# Download new docs: python download_docs.py

# 3. Validate against new version
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```

## Best Practices

1. **Always Start with Docs**: Check documentation before coding
2. **Use Templates**: Generate templates, don't code from scratch
3. **Validate Early**: Run validation during development
4. **Fix Issues Promptly**: Address alignment issues immediately
5. **Update Docs**: Keep documentation updated with code changes
6. **Track Versions**: Monitor API version changes
7. **Document Differences**: If implementation differs, document why

## Troubleshooting

### Framework Not Found
```python
# Add to Python path
import sys
from pathlib import Path
sys.path.insert(0, str(Path("docs/broker-documentation/framework")))
```

### Endpoints Not Found
- Check ENDPOINTS.md format matches expected pattern
- Verify endpoint path matches exactly (case-sensitive)
- Check broker name matches directory name

### Validation Errors
- Ensure code file exists and is valid Python
- Check method names match expected patterns
- Verify imports are correct

## Quick Reference

```python
# Import
from framework import (
    get_endpoint_docs,
    get_endpoint_params,
    suggest_signature,
    DevelopmentHelper,
    DocumentationAlignmentFramework
)

# Quick lookups
docs = get_endpoint_docs("fyers", "/api/v3/orders")
params = get_endpoint_params("fyers", "/api/v3/orders")
sig = suggest_signature("fyers", "/api/v3/orders", "POST")

# Full analysis
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```

## Success Criteria

- ✅ Coverage > 90%
- ✅ Compliance Score > 80%
- ✅ No critical alignment issues
- ✅ Documentation updated within 1 week of changes
- ✅ All endpoints documented

---

**Use this framework to maintain high-quality, well-documented broker implementations!**
