"""
Integration Examples

Examples of how to integrate the documentation alignment framework
into your development workflow.
"""

# Example 1: Pre-commit validation
def pre_commit_validation():
    """Example pre-commit hook"""
    from framework import DocumentationAlignmentFramework
    from pathlib import Path
    import sys
    
    docs_dir = Path(__file__).parent.parent
    framework = DocumentationAlignmentFramework(docs_dir)
    
    reports = framework.analyze_all()
    errors = []
    
    for broker, report in reports.items():
        if report.status.value == "mismatch":
            errors.append(broker)
            print(f"ERROR: {broker} has alignment issues")
            for issue in report.issues[:5]:
                print(f"  - {issue.message}")
    
    if errors:
        print(f"\nFix alignment issues before committing!")
        sys.exit(1)
    
    print("✓ Documentation alignment check passed")


# Example 2: Development helper usage
def development_example():
    """Example usage during development"""
    from framework import DevelopmentHelper, get_endpoint_docs, suggest_signature
    from pathlib import Path
    
    helper = DevelopmentHelper(Path(__file__).parent.parent)
    
    # When implementing a new endpoint
    broker = "fyers"
    endpoint = "/api/v3/orders"
    method = "POST"
    
    # Step 1: Get documentation
    docs = get_endpoint_docs(broker, endpoint)
    print(f"Documentation: {docs}")
    
    # Step 2: Get parameters
    params = helper.get_parameters_for_endpoint(broker, endpoint)
    print(f"Parameters: {params}")
    
    # Step 3: Get suggested signature
    sig = suggest_signature(broker, endpoint, method)
    print(f"Suggested signature: {sig}")
    
    # Step 4: Generate template
    template = helper.generate_code_template(broker, endpoint, method)
    print(f"Template:\n{template}")


# Example 3: CI/CD integration
def cicd_example():
    """Example CI/CD integration"""
    from framework import DocumentationAlignmentFramework
    from pathlib import Path
    import json
    
    docs_dir = Path(__file__).parent.parent
    framework = DocumentationAlignmentFramework(docs_dir)
    
    reports = framework.analyze_all()
    
    # Generate JSON report for CI/CD
    report_data = {}
    for broker, report in reports.items():
        report_data[broker] = {
            "status": report.status.value,
            "coverage": report.coverage,
            "compliance": report.compliance_score,
            "issues_count": len(report.issues)
        }
    
    # Save report
    with open("alignment_report.json", "w") as f:
        json.dump(report_data, f, indent=2)
    
    # Fail CI if compliance < 80%
    min_compliance = 80
    failed = [b for b, r in reports.items() if r.compliance_score < min_compliance]
    
    if failed:
        print(f"FAILED: Brokers below {min_compliance}% compliance: {failed}")
        exit(1)
    
    print("PASSED: All brokers meet compliance threshold")


# Example 4: IDE helper function
def ide_helper_example():
    """Example IDE helper usage"""
    from framework import DevelopmentHelper
    from pathlib import Path
    
    helper = DevelopmentHelper(Path(__file__).parent.parent)
    
    # In your IDE, you can use these functions for autocomplete/help
    
    # Get quick info about an endpoint
    info = helper.get_endpoint_info("fyers", "/api/v3/orders")
    if info:
        print(f"Method: {info['method']}")
        print(f"Description: {info['description']}")
    
    # Get parameters while coding
    params = helper.get_parameters_for_endpoint("fyers", "/api/v3/orders")
    for param in params:
        print(f"  {param['name']}: {'required' if param['required'] else 'optional'}")


# Example 5: Automated documentation update
def auto_doc_update_example():
    """Example of automated documentation updates"""
    from framework import SpecExtractor, DocumentationParser
    from pathlib import Path
    
    broker = "fyers"
    docs_dir = Path(__file__).parent.parent / broker
    
    # Extract from code
    code_extractor = SpecExtractor(broker)
    code_file = Path(__file__).parent.parent.parent.parent / "backend" / "app" / "brokers" / f"{broker}.py"
    code_specs = code_extractor.extract_from_code(code_file)
    
    # Extract from docs
    doc_extractor = SpecExtractor(broker)
    endpoints_file = docs_dir / "ENDPOINTS.md"
    doc_specs = doc_extractor.extract_from_endpoints_md(endpoints_file)
    
    # Merge and find new endpoints in code
    merged = doc_extractor.merge_specs(doc_specs, code_specs)
    
    # Find endpoints in code but not in docs
    doc_endpoints = {f"{s.method}:{s.endpoint}" for s in doc_specs}
    code_endpoints = {f"{s.method}:{s.endpoint}" for s in code_specs}
    new_endpoints = code_endpoints - doc_endpoints
    
    if new_endpoints:
        print(f"New endpoints found in code (not in docs): {new_endpoints}")
        print("Consider updating ENDPOINTS.md")


if __name__ == "__main__":
    print("=" * 60)
    print("Documentation Alignment Framework - Examples")
    print("=" * 60)
    
    print("\n1. Development Helper Example:")
    print("-" * 60)
    development_example()
    
    print("\n2. Pre-commit Validation Example:")
    print("-" * 60)
    # pre_commit_validation()  # Uncomment to run
    
    print("\n3. CI/CD Integration Example:")
    print("-" * 60)
    # cicd_example()  # Uncomment to run
    
    print("\nSee integration_examples.py for full examples")
