"""
Code Validator

Validates code implementation against API documentation specifications.
"""
from typing import Dict, List, Optional, Set
from pathlib import Path
import ast
import re
from dataclasses import dataclass


@dataclass
class ValidationResult:
    """Result of code validation"""
    is_valid: bool
    errors: List[str] = None
    warnings: List[str] = None
    suggestions: List[str] = None
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []
        if self.suggestions is None:
            self.suggestions = []


class CodeValidator:
    """Validates code against API specifications"""
    
    def __init__(self, api_specs: List):
        self.api_specs = api_specs
        self.spec_map = {f"{s.method}:{s.endpoint}": s for s in api_specs}
    
    def validate_method(self, method_code: str, endpoint: str, method: str) -> ValidationResult:
        """Validate a method implementation against API spec"""
        result = ValidationResult(is_valid=True)
        
        spec_key = f"{method}:{endpoint}"
        spec = self.spec_map.get(spec_key)
        
        if not spec:
            result.warnings.append(f"No specification found for {method} {endpoint}")
            return result
        
        # Parse method code
        try:
            tree = ast.parse(method_code)
            method_node = None
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method_node = node
                    break
            
            if not method_node:
                result.errors.append("Could not parse method")
                result.is_valid = False
                return result
            
            # Validate parameters
            self._validate_parameters(method_node, spec, result)
            
            # Validate API call
            self._validate_api_call(method_code, spec, result)
            
        except SyntaxError as e:
            result.errors.append(f"Syntax error: {e}")
            result.is_valid = False
        
        return result
    
    def _validate_parameters(self, method_node, spec, result: ValidationResult):
        """Validate method parameters against spec"""
        code_params = {arg.arg for arg in method_node.args.args}
        spec_params = {p.name for p in spec.parameters if p.required}
        
        missing = spec_params - code_params
        if missing:
            result.errors.append(f"Missing required parameters: {', '.join(missing)}")
            result.is_valid = False
        
        extra = code_params - {p.name for p in spec.parameters}
        if extra:
            result.warnings.append(f"Extra parameters (not in spec): {', '.join(extra)}")
    
    def _validate_api_call(self, code: str, spec, result: ValidationResult):
        """Validate API call matches specification"""
        # Check if API endpoint is called correctly
        endpoint_pattern = spec.endpoint.replace('{', r'\{').replace('}', r'\}')
        pattern = rf'["\']{endpoint_pattern}["\']'
        
        if not re.search(pattern, code):
            result.warnings.append(f"API endpoint '{spec.endpoint}' not found in code")
    
    def validate_file(self, file_path: Path) -> Dict[str, ValidationResult]:
        """Validate all methods in a file"""
        results = {}
        
        if not file_path.exists():
            return results
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        try:
            tree = ast.parse(content)
            
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Try to find associated endpoint from docstring or method name
                    endpoint = self._extract_endpoint_from_method(node)
                    if endpoint:
                        method_code = ast.get_source_segment(content, node) or ""
                        method = self._infer_http_method(node.name, method_code)
                        
                        if method:
                            key = f"{node.name}"
                            results[key] = self.validate_method(method_code, endpoint, method)
        except SyntaxError:
            pass
        
        return results
    
    def _extract_endpoint_from_method(self, node) -> Optional[str]:
        """Extract endpoint from method docstring or name"""
        docstring = ast.get_docstring(node)
        if docstring:
            # Look for endpoint in docstring
            match = re.search(r'endpoint[:\s]+([/\w\-{}]+)', docstring, re.IGNORECASE)
            if match:
                return match.group(1)
        
        # Infer from method name
        name = node.name.lower()
        if 'order' in name:
            return '/orders'
        elif 'quote' in name or 'market' in name:
            return '/market-quote'
        elif 'position' in name:
            return '/positions'
        elif 'trade' in name:
            return '/trades'
        
        return None
    
    def _infer_http_method(self, method_name: str, code: str) -> Optional[str]:
        """Infer HTTP method from method name or code"""
        name_lower = method_name.lower()
        
        if 'place' in name_lower or 'create' in name_lower or 'add' in name_lower:
            return "POST"
        elif 'modify' in name_lower or 'update' in name_lower or 'edit' in name_lower:
            return "PUT"
        elif 'cancel' in name_lower or 'delete' in name_lower or 'remove' in name_lower:
            return "DELETE"
        elif 'get' in name_lower or 'fetch' in name_lower or 'retrieve' in name_lower:
            return "GET"
        
        # Check code for HTTP method calls
        if re.search(r'\.post\(', code, re.IGNORECASE):
            return "POST"
        elif re.search(r'\.put\(', code, re.IGNORECASE):
            return "PUT"
        elif re.search(r'\.delete\(', code, re.IGNORECASE):
            return "DELETE"
        elif re.search(r'\.get\(', code, re.IGNORECASE):
            return "GET"
        
        return None
