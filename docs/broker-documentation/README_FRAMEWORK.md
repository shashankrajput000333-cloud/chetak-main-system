# Broker API Documentation Alignment Framework

## 🎯 Purpose

A comprehensive framework that ensures broker API code implementation stays aligned with official API documentation throughout the development lifecycle.

## 📦 What You Get

### Complete Documentation System
- ✅ Automated download of SDK repositories
- ✅ GitHub MCP integration for file access
- ✅ API documentation tracking
- ✅ Version management

### Alignment Framework
- ✅ Code-documentation alignment validation
- ✅ Development helper functions
- ✅ Code template generation
- ✅ Compliance reporting

## 🚀 Quick Start

### 1. Update Documentation

```bash
cd docs/broker-documentation
python download_docs.py
```

### 2. Use During Development

```python
from framework import get_endpoint_docs, suggest_signature

# Get endpoint info
docs = get_endpoint_docs("fyers", "/api/v3/orders")
sig = suggest_signature("fyers", "/api/v3/orders", "POST")
```

### 3. Validate Alignment

```bash
python framework/cli.py check
```

## 📚 Documentation

- **FRAMEWORK.md** - Framework overview
- **framework/README.md** - Framework details
- **framework/QUICK_START.md** - Quick start guide
- **framework/USAGE_GUIDE.md** - Usage guide
- **framework/DEVELOPER_WORKFLOW.md** - Workflow integration
- **framework/ARCHITECTURE.md** - Architecture details
- **IMPLEMENTATION_GUIDE.md** - Implementation guide

## 🔧 Components

### Documentation Management
- `download_docs.py` - Download SDK repos and docs
- `update_docs.py` - Update documentation
- `check_updates.py` - Check for updates

### Alignment Framework
- `framework/doc_alignment_framework.py` - Main framework
- `framework/development_helper.py` - Developer helpers
- `framework/api_spec_extractor.py` - Specification extraction
- `framework/code_validator.py` - Code validation
- `framework/cli.py` - Command-line interface

## 💡 Usage Examples

### Check Endpoint Documentation
```bash
python framework/cli.py docs --broker fyers --endpoint "/api/v3/orders"
```

### Get Method Signature
```bash
python framework/cli.py signature --broker fyers --endpoint "/api/v3/orders" --method POST
```

### Generate Code Template
```bash
python framework/cli.py template --broker fyers --endpoint "/api/v3/orders" --method POST
```

### Validate Alignment
```bash
python framework/cli.py check --broker fyers
```

## 🔄 Workflow Integration

### Pre-commit Hook
```python
# .git/hooks/pre-commit
python docs/broker-documentation/framework/run_validation.py
```

### CI/CD
```yaml
- name: Validate Alignment
  run: python docs/broker-documentation/framework/cli.py check
```

### IDE Integration
- Add framework to Python path
- Use autocomplete
- Create snippets

## 📊 Current Status

- ✅ All SDK repositories downloaded
- ✅ Documentation tracking operational
- ✅ Framework components created
- ✅ CLI interface working
- ✅ Integration examples provided

## 🎓 Next Steps

1. **Set up pre-commit hook** for automatic validation
2. **Integrate into CI/CD** for continuous validation
3. **Use during development** for alignment
4. **Update documentation** regularly
5. **Monitor compliance** scores

---

**Framework Status**: ✅ Production Ready
**Last Updated**: 2026-01-18
