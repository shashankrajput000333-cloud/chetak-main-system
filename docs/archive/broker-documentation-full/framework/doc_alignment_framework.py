"""
Broker API Documentation Alignment Framework

This framework ensures code implementation stays aligned with official API documentation.
"""
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import json
import ast
import re
from datetime import datetime


class AlignmentStatus(str, Enum):
    """Alignment status between code and documentation"""
    ALIGNED = "aligned"
    MISMATCH = "mismatch"
    MISSING = "missing"
    EXTRA = "extra"
    OUTDATED = "outdated"


@dataclass
class APIEndpoint:
    """Represents an API endpoint from documentation"""
    method: str  # GET, POST, PUT, DELETE
    path: str
    description: str = ""
    parameters: Dict[str, Dict] = field(default_factory=dict)  # param_name -> {type, required, description}
    response_schema: Dict = field(default_factory=dict)
    examples: List[Dict] = field(default_factory=list)
    version: str = ""
    broker: str = ""


@dataclass
class CodeMethod:
    """Represents a code method that implements an API"""
    name: str
    file_path: str
    line_number: int
    parameters: Dict[str, str] = field(default_factory=dict)  # param_name -> type_hint
    return_type: str = ""
    docstring: str = ""
    api_endpoint: Optional[str] = None  # Linked endpoint path


@dataclass
class AlignmentIssue:
    """Represents an alignment issue between code and docs"""
    severity: str  # error, warning, info
    category: str  # parameter, endpoint, response, version
    message: str
    code_location: Optional[str] = None
    doc_location: Optional[str] = None
    suggestion: str = ""


@dataclass
class AlignmentReport:
    """Report of alignment analysis"""
    broker: str
    timestamp: datetime
    status: AlignmentStatus
    issues: List[AlignmentIssue] = field(default_factory=list)
    coverage: float = 0.0  # Percentage of documented endpoints implemented
    compliance_score: float = 0.0  # Overall compliance score (0-100)


class DocumentationParser:
    """Parses documentation to extract API specifications"""
    
    def __init__(self, broker_name: str, docs_dir: Path):
        self.broker_name = broker_name
        self.docs_dir = docs_dir
        self.endpoints: List[APIEndpoint] = []
    
    def parse_endpoints_file(self, endpoints_file: Path) -> List[APIEndpoint]:
        """Parse ENDPOINTS.md file to extract endpoint definitions"""
        endpoints = []
        
        if not endpoints_file.exists():
            return endpoints
        
        with open(endpoints_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract endpoint definitions using regex
        # Pattern: `METHOD /path` - Description
        pattern = r'- `(GET|POST|PUT|DELETE|PATCH)\s+([^\s`]+)`\s*-\s*(.+?)(?=\n- `|\n##|\Z)'
        matches = re.finditer(pattern, content, re.MULTILINE | re.DOTALL)
        
        for match in matches:
            if match.lastindex >= 3:
                method = match.group(1)
                path = match.group(2)
                description = match.group(3).strip() if match.lastindex >= 3 else ""
            else:
                continue
            
            endpoint = APIEndpoint(
                method=method,
                path=path,
                description=description,
                broker=self.broker_name
            )
            endpoints.append(endpoint)
        
        return endpoints
    
    def parse_summary_file(self, summary_file: Path) -> Dict:
        """Parse SUMMARY.md to extract API version and key info"""
        info = {}
        
        if not summary_file.exists():
            return info
        
        with open(summary_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract version info
        version_match = re.search(r'\*\*API Version\*\*:\s*([^\n]+)', content)
        if version_match:
            info['api_version'] = version_match.group(1).strip()
        
        # Extract SDK version
        sdk_match = re.search(r'\*\*SDK Package\*\*:\s*`([^`]+)`', content)
        if sdk_match:
            info['sdk_package'] = sdk_match.group(1)
        
        return info


class CodeAnalyzer:
    """Analyzes code to extract API implementation details"""
    
    def __init__(self, broker_name: str, code_dir: Path):
        self.broker_name = broker_name
        self.code_dir = code_dir
        self.methods: List[CodeMethod] = []
    
    def analyze_broker_file(self, broker_file: Path) -> List[CodeMethod]:
        """Analyze broker implementation file"""
        methods = []
        
        if not broker_file.exists():
            return methods
        
        with open(broker_file, 'r', encoding='utf-8') as f:
            content = f.read()
            tree = ast.parse(content)
        
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) or isinstance(node, ast.FunctionDef):
                method = self._extract_method_info(node, broker_file)
                if method:
                    methods.append(method)
        
        return methods
    
    def _extract_method_info(self, node: ast.FunctionDef, file_path: Path) -> Optional[CodeMethod]:
        """Extract method information from AST node"""
        # Check if method is part of broker implementation
        method_name = node.name
        
        # Extract parameters
        parameters = {}
        for arg in node.args.args:
            param_name = arg.arg
            param_type = "Any"
            if arg.annotation:
                param_type = ast.unparse(arg.annotation) if hasattr(ast, 'unparse') else str(arg.annotation)
            parameters[param_name] = param_type
        
        # Extract return type
        return_type = ""
        if node.returns:
            return_type = ast.unparse(node.returns) if hasattr(ast, 'unparse') else str(node.returns)
        
        # Extract docstring
        docstring = ast.get_docstring(node) or ""
        
        # Extract API endpoint from docstring or method name
        api_endpoint = self._extract_endpoint_from_docstring(docstring)
        
        return CodeMethod(
            name=method_name,
            file_path=str(file_path),
            line_number=node.lineno,
            parameters=parameters,
            return_type=return_type,
            docstring=docstring,
            api_endpoint=api_endpoint
        )
    
    def _extract_endpoint_from_docstring(self, docstring: str) -> Optional[str]:
        """Extract API endpoint path from docstring"""
        # Look for patterns like "/api/v3/orders" or "GET /orders"
        patterns = [
            (r'(GET|POST|PUT|DELETE|PATCH)\s+([/\w\-{}]+)', 2),  # Group 2 is path
            (r'`([/\w\-{}]+)`', 1),  # Group 1 is path
            (r'endpoint[:\s]+([/\w\-{}]+)', 1),  # Group 1 is path
        ]
        
        for pattern, group_num in patterns:
            match = re.search(pattern, docstring, re.IGNORECASE)
            if match and match.lastindex >= group_num:
                return match.group(group_num)
        
        return None


class AlignmentValidator:
    """Validates alignment between code and documentation"""
    
    def __init__(self, endpoints: List[APIEndpoint], methods: List[CodeMethod]):
        self.endpoints = endpoints
        self.methods = methods
        self.issues: List[AlignmentIssue] = []
    
    def validate(self) -> AlignmentReport:
        """Perform comprehensive validation"""
        self.issues = []
        
        # Check endpoint coverage
        self._check_endpoint_coverage()
        
        # Check parameter alignment
        self._check_parameter_alignment()
        
        # Check method naming
        self._check_method_naming()
        
        # Calculate metrics
        coverage = self._calculate_coverage()
        compliance = self._calculate_compliance()
        
        # Determine overall status
        status = AlignmentStatus.ALIGNED
        if any(i.severity == "error" for i in self.issues):
            status = AlignmentStatus.MISMATCH
        elif coverage < 0.8:
            status = AlignmentStatus.MISSING
        
        return AlignmentReport(
            broker=self.endpoints[0].broker if self.endpoints else "unknown",
            timestamp=datetime.now(),
            status=status,
            issues=self.issues,
            coverage=coverage,
            compliance_score=compliance
        )
    
    def _check_endpoint_coverage(self):
        """Check if all documented endpoints are implemented"""
        documented_paths = {e.path for e in self.endpoints}
        implemented_paths = {m.api_endpoint for m in self.methods if m.api_endpoint}
        
        missing = documented_paths - implemented_paths
        for path in missing:
            self.issues.append(AlignmentIssue(
                severity="warning",
                category="endpoint",
                message=f"Documented endpoint not implemented: {path}",
                doc_location=path,
                suggestion=f"Implement method for endpoint: {path}"
            ))
    
    def _check_parameter_alignment(self):
        """Check if method parameters match endpoint parameters"""
        # Map endpoints by path
        endpoint_map = {e.path: e for e in self.endpoints}
        
        for method in self.methods:
            if not method.api_endpoint:
                continue
            
            endpoint = endpoint_map.get(method.api_endpoint)
            if not endpoint:
                continue
            
            # Compare parameters
            doc_params = set(endpoint.parameters.keys())
            code_params = set(method.parameters.keys())
            
            missing_params = doc_params - code_params
            extra_params = code_params - doc_params
            
            for param in missing_params:
                self.issues.append(AlignmentIssue(
                    severity="warning",
                    category="parameter",
                    message=f"Missing parameter '{param}' in {method.name}",
                    code_location=f"{method.file_path}:{method.line_number}",
                    doc_location=method.api_endpoint,
                    suggestion=f"Add parameter '{param}' to method {method.name}"
                ))
    
    def _check_method_naming(self):
        """Check if method names follow conventions"""
        # Check for common naming patterns
        for method in self.methods:
            if method.api_endpoint:
                # Suggest naming based on endpoint
                suggested_name = self._suggest_method_name(method.api_endpoint)
                if suggested_name and method.name.lower() != suggested_name.lower():
                    self.issues.append(AlignmentIssue(
                        severity="info",
                        category="naming",
                        message=f"Method name '{method.name}' doesn't match endpoint pattern",
                        code_location=f"{method.file_path}:{method.line_number}",
                        suggestion=f"Consider renaming to '{suggested_name}'"
                    ))
    
    def _suggest_method_name(self, endpoint: str) -> Optional[str]:
        """Suggest method name based on endpoint"""
        # Extract action from endpoint
        parts = endpoint.strip('/').split('/')
        if len(parts) > 0:
            action = parts[-1]
            # Convert to method name
            return action.replace('-', '_').replace('{', '').replace('}', '')
        return None
    
    def _calculate_coverage(self) -> float:
        """Calculate endpoint coverage percentage"""
        if not self.endpoints:
            return 0.0
        
        documented_count = len(self.endpoints)
        implemented_count = len([m for m in self.methods if m.api_endpoint])
        
        return implemented_count / documented_count if documented_count > 0 else 0.0
    
    def _calculate_compliance(self) -> float:
        """Calculate overall compliance score"""
        if not self.issues:
            return 100.0
        
        # Weight issues by severity
        error_weight = 10
        warning_weight = 5
        info_weight = 1
        
        total_penalty = sum(
            error_weight if i.severity == "error" else
            warning_weight if i.severity == "warning" else
            info_weight
            for i in self.issues
        )
        
        # Normalize to 0-100 scale
        max_penalty = len(self.endpoints) * error_weight
        compliance = max(0, 100 - (total_penalty / max_penalty * 100)) if max_penalty > 0 else 100
        
        return compliance


class DocumentationAlignmentFramework:
    """Main framework class for documentation alignment"""
    
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.brokers = ["zerodha", "fyers", "shoonya", "upstox"]
    
    def analyze_broker(self, broker_name: str) -> AlignmentReport:
        """Analyze alignment for a specific broker"""
        docs_dir = self.base_dir / broker_name
        code_dir = Path(__file__).parent.parent.parent.parent / "backend" / "app" / "brokers"
        
        # Parse documentation
        parser = DocumentationParser(broker_name, docs_dir)
        endpoints_file = docs_dir / "ENDPOINTS.md"
        endpoints = parser.parse_endpoints_file(endpoints_file)
        
        # Analyze code
        analyzer = CodeAnalyzer(broker_name, code_dir)
        broker_file = code_dir / f"{broker_name}.py"
        methods = analyzer.analyze_broker_file(broker_file)
        
        # Validate alignment
        validator = AlignmentValidator(endpoints, methods)
        report = validator.validate()
        
        return report
    
    def analyze_all(self) -> Dict[str, AlignmentReport]:
        """Analyze all brokers"""
        reports = {}
        for broker in self.brokers:
            try:
                reports[broker] = self.analyze_broker(broker)
            except Exception as e:
                print(f"Error analyzing {broker}: {e}")
        return reports
    
    def generate_report(self, reports: Dict[str, AlignmentReport]) -> str:
        """Generate human-readable report"""
        lines = []
        lines.append("=" * 80)
        lines.append("Broker API Documentation Alignment Report")
        lines.append("=" * 80)
        lines.append(f"Generated: {datetime.now().isoformat()}")
        lines.append("")
        
        for broker, report in reports.items():
            lines.append(f"\n{'=' * 80}")
            lines.append(f"Broker: {broker.upper()}")
            lines.append(f"{'=' * 80}")
            lines.append(f"Status: {report.status.value}")
            lines.append(f"Coverage: {report.coverage * 100:.1f}%")
            lines.append(f"Compliance Score: {report.compliance_score:.1f}/100")
            lines.append(f"Issues Found: {len(report.issues)}")
            lines.append("")
            
            if report.issues:
                lines.append("Issues:")
                for issue in report.issues[:10]:  # Show first 10
                    lines.append(f"  [{issue.severity.upper()}] {issue.category}: {issue.message}")
                    if issue.suggestion:
                        lines.append(f"    Suggestion: {issue.suggestion}")
                if len(report.issues) > 10:
                    lines.append(f"  ... and {len(report.issues) - 10} more issues")
        
        return "\n".join(lines)


def main():
    """Main entry point"""
    import sys
    
    base_dir = Path(__file__).parent.parent
    framework = DocumentationAlignmentFramework(base_dir)
    
    if len(sys.argv) > 1:
        broker = sys.argv[1]
        report = framework.analyze_broker(broker)
        print(framework.generate_report({broker: report}))
    else:
        reports = framework.analyze_all()
        print(framework.generate_report(reports))


if __name__ == "__main__":
    main()
