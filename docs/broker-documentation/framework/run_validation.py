#!/usr/bin/env python3
"""
Run Documentation Alignment Validation

Quick script to validate code alignment with documentation.
"""
import sys
from pathlib import Path
from doc_alignment_framework import DocumentationAlignmentFramework


def main():
    """Main validation function"""
    # Get docs directory (parent of framework)
    framework_dir = Path(__file__).parent
    docs_dir = framework_dir.parent
    
    framework = DocumentationAlignmentFramework(docs_dir)
    
    if len(sys.argv) > 1:
        # Analyze specific broker
        broker = sys.argv[1]
        print(f"Analyzing {broker}...")
        report = framework.analyze_broker(broker)
        print(framework.generate_report({broker: report}))
    else:
        # Analyze all brokers
        print("Analyzing all brokers...")
        reports = framework.analyze_all()
        print(framework.generate_report(reports))
        
        # Summary
        print("\n" + "=" * 80)
        print("Summary")
        print("=" * 80)
        for broker, report in reports.items():
            status_icon = "✓" if report.status.value == "aligned" else "⚠" if report.status.value == "mismatch" else "✗"
            print(f"{status_icon} {broker:10} | Coverage: {report.coverage*100:5.1f}% | Compliance: {report.compliance_score:5.1f}/100 | Issues: {len(report.issues)}")


if __name__ == "__main__":
    main()
