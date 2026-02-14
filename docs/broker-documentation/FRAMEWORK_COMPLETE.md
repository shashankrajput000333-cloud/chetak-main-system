# Documentation Alignment Framework - Complete Guide

## 🎯 Framework Overview

A comprehensive, production-ready framework for maintaining alignment between broker API documentation and code implementation. This framework ensures that your code stays synchronized with official API documentation throughout the development lifecycle.

## 📁 Framework Structure

```
framework/
├── __init__.py                    # Framework exports
├── doc_alignment_framework.py     # Main alignment framework
├── api_spec_extractor.py          # Specification extraction
├── code_validator.py              # Code validation
├── development_helper.py          # Developer helpers
├── cli.py                         # Command-line interface
├── run_validation.py              # Quick validation script
├── integration_examples.py        # Integration examples
├── README.md                      # Framework overview
├── QUICK_START.md                 # Quick start guide
├── USAGE_GUIDE.md                 # Detailed usage
├── DEVELOPER_WORKFLOW.md          # Workflow integration
├── ARCHITECTURE.md                # System architecture
└── FRAMEWORK_SUMMARY.md           # Summary document
```

## 🚀 Quick Start

### Installation

No installation needed! Framework is part of the documentation system.

### Basic Usage

```python
# Import framework
from framework import (
    get_endpoint_docs,
    get_endpoint_params,
    suggest_signature,
    DocumentationAlignmentFramework
)

# Quick lookups
docs = get_endpoint_docs("fyers", "/api/v3/orders")
params = get_endpoint_params("fyers", "/api/v3/orders")
sig = suggest_signature("fyers", "/api/v3/orders", "POST")

# Full analysis
from pathlib import Path
framework = DocumentationAlignmentFramework(Path("docs/broker-documentation"))
report = framework.analyze_broker("fyers")
```

### CLI Usage

```bash
# Check alignment
python framework/cli.py check

# Get endpoint info
python framework/cli.py docs --broker fyers --endpoint "/api/v3/orders"

# Get parameters
python framework/cli.py params --broker fyers --endpoint "/api/v3/orders"

# Get signature
python framework/cli.py signature --broker fyers --endpoint "/api/v3/orders" --method POST

# Generate template
python framework/cli.py template --broker fyers --endpoint "/api/v3/orders" --method POST
```

## 🔧 Core Components

### 1. DocumentationAlignmentFramework

**Purpose**: Main framework orchestrator

**Usage**:
```python
framework = DocumentationAlignmentFramework(docs_dir)
report = framework.analyze_broker("fyers")
print(f"Coverage: {report.coverage * 100}%")
print(f"Compliance: {report.compliance_score}/100")
```

**Features**:
- Analyzes alignment between code and docs
- Generates compliance reports
- Identifies gaps and mismatches
- Provides actionable suggestions

### 2. DevelopmentHelper

**Purpose**: Developer-friendly helper functions

**Usage**:
```python
helper = DevelopmentHelper(docs_dir)
info = helper.get_endpoint_info("fyers", "/api/v3/orders")
params = helper.get_parameters_for_endpoint("fyers", "/api/v3/orders")
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
```

**Features**:
- Quick endpoint lookups
- Parameter extraction
- Signature suggestions
- Code template generation

### 3. SpecExtractor

**Purpose**: Extract API specifications

**Usage**:
```python
extractor = SpecExtractor("fyers")
specs = extractor.extract_from_endpoints_md(endpoints_file)
extractor.export_to_json(specs, output_file)
```

**Features**:
- Parse documentation files
- Extract from code
- Merge specifications
- Export to JSON/OpenAPI

### 4. CodeValidator

**Purpose**: Validate code against specifications

**Usage**:
```python
validator = CodeValidator(api_specs)
result = validator.validate_file(code_file)
```

**Features**:
- Parameter validation
- API call validation
- Method signature validation

## 🔄 Development Workflow

### Stage 1: Research (Before Coding)

```python
# Check documentation
docs = get_endpoint_docs("fyers", "/api/v3/orders")
params = get_endpoint_params("fyers", "/api/v3/orders")
```

### Stage 2: Design (Planning)

```python
# Get signature suggestion
sig = suggest_signature("fyers", "/api/v3/orders", "POST")

# Generate template
template = helper.generate_code_template("fyers", "/api/v3/orders", "POST")
```

### Stage 3: Implementation (Coding)

```python
# Use template as starting point
# Reference documentation in docstring
# Match parameter names with docs
```

### Stage 4: Validation (After Coding)

```python
# Validate alignment
framework = DocumentationAlignmentFramework(docs_dir)
report = framework.analyze_broker("fyers")

# Review issues
for issue in report.issues:
    print(f"[{issue.severity}] {issue.message}")
```

### Stage 5: Integration (Before Commit)

```bash
# Run validation
python framework/cli.py check --broker fyers
```

## 🔌 Integration Points

### Pre-commit Hook

```python
# .git/hooks/pre-commit
python docs/broker-documentation/framework/run_validation.py
```

### CI/CD Pipeline

```yaml
- name: Validate Alignment
  run: python docs/broker-documentation/framework/cli.py check
```

### IDE Integration

- Add framework to Python path
- Use autocomplete for helper functions
- Create snippets for common patterns

## 📊 Metrics & Reporting

The framework provides:

- **Coverage**: Percentage of documented endpoints implemented
- **Compliance Score**: Overall alignment score (0-100)
- **Status**: aligned, mismatch, missing, outdated
- **Issues**: List of alignment issues with suggestions

## 🎓 Usage Examples

### Example 1: Implementing New Endpoint

```python
# 1. Check docs
docs = get_endpoint_docs("fyers", "/api/v3/positions")
params = get_endpoint_params("fyers", "/api/v3/positions")

# 2. Get signature
sig = suggest_signature("fyers", "/api/v3/positions", "GET")

# 3. Generate template
template = helper.generate_code_template("fyers", "/api/v3/positions", "GET")

# 4. Implement using template

# 5. Validate
report = framework.analyze_broker("fyers")
```

### Example 2: Updating Existing Method

```python
# 1. Check alignment
report = framework.analyze_broker("fyers")

# 2. Find issues
for issue in report.issues:
    if "modify_order" in issue.code_location:
        print(f"Issue: {issue.message}")
        print(f"Fix: {issue.suggestion}")

# 3. Update code
```

### Example 3: API Version Update

```python
# 1. Check version
parser = DocumentationParser("fyers", docs_dir)
info = parser.parse_summary_file(summary_file)
print(f"API version: {info.get('api_version')}")

# 2. Update docs
# Run: python download_docs.py

# 3. Validate
report = framework.analyze_broker("fyers")
```

## 🛠️ Customization

### Adding Custom Validators

```python
class CustomValidator:
    def validate(self, endpoint, method):
        # Custom validation logic
        pass
```

### Adding Custom Extractors

```python
class CustomExtractor(SpecExtractor):
    def extract_from_custom_source(self, source):
        # Custom extraction logic
        pass
```

## 📚 Documentation Files

- **README.md** - Framework overview and features
- **QUICK_START.md** - Quick start guide
- **USAGE_GUIDE.md** - Detailed usage instructions
- **DEVELOPER_WORKFLOW.md** - Workflow integration guide
- **ARCHITECTURE.md** - System architecture details
- **FRAMEWORK_SUMMARY.md** - Complete summary
- **FRAMEWORK_COMPLETE.md** - This file

## ✅ Success Criteria

- Coverage > 90%
- Compliance Score > 80%
- No critical alignment issues
- Documentation updated within 1 week of changes
- All endpoints documented

## 🎯 Key Benefits

1. **Prevents Drift**: Keeps code aligned with docs
2. **Saves Time**: Quick lookups and templates
3. **Improves Quality**: Validates before commit
4. **Enhances Collaboration**: Shared understanding
5. **Maintains Consistency**: Standardized approach

## 🔮 Future Enhancements

- Real-time IDE integration
- Automated code generation
- API change detection
- Version migration helpers
- Test case generation
- Visual compliance dashboard

---

**Framework Version**: 1.0.0
**Status**: ✅ Production Ready
**Last Updated**: 2026-01-18

**Use this framework to maintain high-quality, well-documented broker implementations!**
