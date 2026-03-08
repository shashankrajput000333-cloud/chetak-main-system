#!/usr/bin/env python3
"""
CLI Tool for Documentation Alignment Framework

Easy-to-use command-line interface for the framework.
"""
import sys
import argparse
from pathlib import Path
from typing import Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from doc_alignment_framework import DocumentationAlignmentFramework
from development_helper import DevelopmentHelper
from api_spec_extractor import SpecExtractor


def cmd_check(args):
    """Check alignment for broker(s)"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    framework = DocumentationAlignmentFramework(docs_dir)
    
    if args.broker:
        # Check specific broker
        report = framework.analyze_broker(args.broker)
        print(framework.generate_report({args.broker: report}))
    else:
        # Check all brokers
        reports = framework.analyze_all()
        print(framework.generate_report(reports))


def cmd_docs(args):
    """Get endpoint documentation"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    helper = DevelopmentHelper(docs_dir)
    
    info = helper.get_endpoint_info(args.broker, args.endpoint)
    if info:
        print(f"Method: {info['method']}")
        print(f"Endpoint: {info['endpoint']}")
        print(f"Description: {info['description']}")
    else:
        print(f"No documentation found for {args.endpoint}")


def cmd_params(args):
    """Get endpoint parameters"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    helper = DevelopmentHelper(docs_dir)
    
    params = helper.get_parameters_for_endpoint(args.broker, args.endpoint)
    if params:
        print(f"Parameters for {args.endpoint}:")
        for param in params:
            req = "required" if param['required'] else "optional"
            print(f"  - {param['name']} ({req}): {param['description']}")
    else:
        print(f"No parameters found for {args.endpoint}")


def cmd_signature(args):
    """Get suggested method signature"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    helper = DevelopmentHelper(docs_dir)
    
    sig = helper.suggest_method_signature(args.broker, args.endpoint, args.method)
    print(sig)


def cmd_template(args):
    """Generate code template"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    helper = DevelopmentHelper(docs_dir)
    
    template = helper.generate_code_template(args.broker, args.endpoint, args.method)
    print(template)


def cmd_extract(args):
    """Extract API specifications"""
    docs_dir = Path(args.docs_dir) if args.docs_dir else Path(__file__).parent.parent
    extractor = SpecExtractor(args.broker)
    
    endpoints_file = docs_dir / args.broker / "ENDPOINTS.md"
    specs = extractor.extract_from_endpoints_md(endpoints_file)
    
    if args.format == "json":
        output = docs_dir / args.broker / f"{args.broker}_spec.json"
        extractor.export_to_json(specs, output)
        print(f"Exported {len(specs)} specifications to {output}")
    elif args.format == "openapi":
        output = docs_dir / args.broker / f"{args.broker}_openapi.yaml"
        extractor.export_to_openapi(specs, output)
        print(f"Exported {len(specs)} specifications to {output}")
    else:
        print(f"Found {len(specs)} specifications:")
        for spec in specs:
            print(f"  {spec.method} {spec.endpoint}")


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Broker API Documentation Alignment Framework CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Check alignment for all brokers
  python cli.py check

  # Check specific broker
  python cli.py check --broker fyers

  # Get endpoint documentation
  python cli.py docs --broker fyers --endpoint "/api/v3/orders"

  # Get endpoint parameters
  python cli.py params --broker fyers --endpoint "/api/v3/orders"

  # Get suggested signature
  python cli.py signature --broker fyers --endpoint "/api/v3/orders" --method POST

  # Generate code template
  python cli.py template --broker fyers --endpoint "/api/v3/orders" --method POST

  # Extract specifications
  python cli.py extract --broker fyers --format json
        """
    )
    
    parser.add_argument(
        "--docs-dir",
        type=str,
        help="Path to broker-documentation directory (default: parent directory)"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Check command
    check_parser = subparsers.add_parser("check", help="Check documentation alignment")
    check_parser.add_argument("--broker", type=str, help="Specific broker to check")
    check_parser.set_defaults(func=cmd_check)
    
    # Docs command
    docs_parser = subparsers.add_parser("docs", help="Get endpoint documentation")
    docs_parser.add_argument("--broker", type=str, required=True, help="Broker name")
    docs_parser.add_argument("--endpoint", type=str, required=True, help="Endpoint path")
    docs_parser.set_defaults(func=cmd_docs)
    
    # Params command
    params_parser = subparsers.add_parser("params", help="Get endpoint parameters")
    params_parser.add_argument("--broker", type=str, required=True, help="Broker name")
    params_parser.add_argument("--endpoint", type=str, required=True, help="Endpoint path")
    params_parser.set_defaults(func=cmd_params)
    
    # Signature command
    sig_parser = subparsers.add_parser("signature", help="Get suggested method signature")
    sig_parser.add_argument("--broker", type=str, required=True, help="Broker name")
    sig_parser.add_argument("--endpoint", type=str, required=True, help="Endpoint path")
    sig_parser.add_argument("--method", type=str, required=True, choices=["GET", "POST", "PUT", "DELETE"], help="HTTP method")
    sig_parser.set_defaults(func=cmd_signature)
    
    # Template command
    template_parser = subparsers.add_parser("template", help="Generate code template")
    template_parser.add_argument("--broker", type=str, required=True, help="Broker name")
    template_parser.add_argument("--endpoint", type=str, required=True, help="Endpoint path")
    template_parser.add_argument("--method", type=str, required=True, choices=["GET", "POST", "PUT", "DELETE"], help="HTTP method")
    template_parser.set_defaults(func=cmd_template)
    
    # Extract command
    extract_parser = subparsers.add_parser("extract", help="Extract API specifications")
    extract_parser.add_argument("--broker", type=str, required=True, help="Broker name")
    extract_parser.add_argument("--format", type=str, choices=["json", "openapi"], default="json", help="Output format")
    extract_parser.set_defaults(func=cmd_extract)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    args.func(args)


if __name__ == "__main__":
    main()
