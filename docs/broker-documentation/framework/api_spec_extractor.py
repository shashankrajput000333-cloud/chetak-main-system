"""
API Specification Extractor

Extracts API specifications from various documentation formats
and creates structured API definitions.
"""
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from pathlib import Path
import re
import json

# Optional yaml import for OpenAPI export
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


@dataclass
class APIParameter:
    """API parameter specification"""
    name: str
    type: str
    required: bool = False
    description: str = ""
    default: Optional[str] = None
    enum: List[str] = field(default_factory=list)
    example: Optional[str] = None


@dataclass
class APIResponse:
    """API response specification"""
    status_code: int
    schema: Dict = field(default_factory=dict)
    description: str = ""
    example: Dict = field(default_factory=dict)


@dataclass
class APISpecification:
    """Complete API specification"""
    broker: str
    endpoint: str
    method: str
    description: str = ""
    parameters: List[APIParameter] = field(default_factory=list)
    request_body: Dict = field(default_factory=dict)
    responses: List[APIResponse] = field(default_factory=list)
    examples: List[Dict] = field(default_factory=list)
    version: str = ""
    tags: List[str] = field(default_factory=list)


class SpecExtractor:
    """Extracts API specifications from documentation"""
    
    def __init__(self, broker_name: str):
        self.broker_name = broker_name
    
    def extract_from_endpoints_md(self, file_path: Path) -> List[APISpecification]:
        """Extract specifications from ENDPOINTS.md"""
        specs = []
        
        if not file_path.exists():
            return specs
        
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract endpoint sections
        sections = self._split_into_sections(content)
        
        for section in sections:
            spec = self._parse_endpoint_section(section)
            if spec:
                specs.append(spec)
        
        return specs
    
    def _split_into_sections(self, content: str) -> List[str]:
        """Split content into endpoint sections"""
        # Split by ## headers (endpoint categories)
        sections = re.split(r'\n## ', content)
        return sections[1:] if len(sections) > 1 else []
    
    def _parse_endpoint_section(self, section: str) -> Optional[APISpecification]:
        """Parse a single endpoint section"""
        # Extract method and path
        method_match = re.search(r'- `(GET|POST|PUT|DELETE|PATCH)\s+([^\s`]+)`', section)
        if not method_match:
            return None
        
        if method_match.lastindex >= 2:
            method = method_match.group(1)
            path = method_match.group(2)
            full_match = method_match.group(0)
            description = full_match.split('` - ')[1].split('\n')[0] if '` - ' in full_match else ""
        else:
            return None
        
        # Extract parameters from description or code blocks
        parameters = self._extract_parameters(section)
        
        return APISpecification(
            broker=self.broker_name,
            endpoint=path,
            method=method,
            description=description,
            parameters=parameters
        )
    
    def _extract_parameters(self, section: str) -> List[APIParameter]:
        """Extract parameters from section"""
        parameters = []
        
        # Look for parameter lists
        param_pattern = r'- `(\w+)`\s*-\s*(.+?)(?=\n- `|\n\n|\Z)'
        matches = re.finditer(param_pattern, section)
        
        for match in matches:
            if match.lastindex >= 2:
                param_name = match.group(1)
                param_desc = match.group(2).strip()
            else:
                continue
            
            # Try to infer type from description
            param_type = "str"
            if "int" in param_desc.lower() or "quantity" in param_desc.lower():
                param_type = "int"
            elif "float" in param_desc.lower() or "price" in param_desc.lower():
                param_type = "float"
            elif "bool" in param_desc.lower():
                param_type = "bool"
            
            required = "optional" not in param_desc.lower() and "default" not in param_desc.lower()
            
            parameters.append(APIParameter(
                name=param_name,
                type=param_type,
                required=required,
                description=param_desc
            ))
        
        return parameters
    
    def extract_from_code(self, code_file: Path) -> List[APISpecification]:
        """Extract API specifications from code implementation"""
        specs = []
        
        if not code_file.exists():
            return specs        
        with open(code_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract API calls (requests, SDK methods, etc.)
        # Pattern: self.client.get/post/put/delete(...)
        api_patterns = [
            r'self\.(\w+)\.(get|post|put|delete|patch)\(["\']([^"\']+)["\']',
            r'(\w+)\.(get|post|put|delete|patch)\(["\']([^"\']+)["\']',
        ]
        
        for pattern in api_patterns:
            matches = re.finditer(pattern, content, re.IGNORECASE)
            for match in matches:
                method = match.group(2).upper()
                path = match.group(3)
                
                spec = APISpecification(
                    broker=self.broker_name,
                    endpoint=path,
                    method=method,
                    description=f"Extracted from code: {code_file.name}"
                )
                specs.append(spec)
        
        return specs
    
    def merge_specs(self, doc_specs: List[APISpecification], code_specs: List[APISpecification]) -> List[APISpecification]:
        """Merge documentation and code specifications"""
        merged = {}
        
        # Add doc specs
        for spec in doc_specs:
            key = f"{spec.method}:{spec.endpoint}"
            merged[key] = spec
        
        # Merge code specs (add if not exists, update if exists)
        for spec in code_specs:
            key = f"{spec.method}:{spec.endpoint}"
            if key not in merged:
                merged[key] = spec
            else:
                # Merge parameters
                existing = merged[key]
                existing.parameters.extend(spec.parameters)
        
        return list(merged.values())
    
    def export_to_json(self, specs: List[APISpecification], output_file: Path):
        """Export specifications to JSON"""
        data = []
        for spec in specs:
            data.append({
                "broker": spec.broker,
                "endpoint": spec.endpoint,
                "method": spec.method,
                "description": spec.description,
                "parameters": [
                    {
                        "name": p.name,
                        "type": p.type,
                        "required": p.required,
                        "description": p.description
                    }
                    for p in spec.parameters
                ],
                "version": spec.version
            })
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    
    def export_to_openapi(self, specs: List[APISpecification], output_file: Path):
        """Export specifications to OpenAPI format"""
        if not HAS_YAML:
            raise ImportError("yaml module required for OpenAPI export. Install with: pip install pyyaml")
        
        openapi_spec = {
            "openapi": "3.0.0",
            "info": {
                "title": f"{self.broker_name.title()} API",
                "version": specs[0].version if specs else "1.0.0"
            },
            "paths": {}
        }
        
        for spec in specs:
            path = spec.endpoint
            method = spec.method.lower()
            
            if path not in openapi_spec["paths"]:
                openapi_spec["paths"][path] = {}
            
            openapi_spec["paths"][path][method] = {
                "summary": spec.description,
                "parameters": [
                    {
                        "name": p.name,
                        "in": "query" if method == "get" else "body",
                        "required": p.required,
                        "schema": {"type": p.type},
                        "description": p.description
                    }
                    for p in spec.parameters
                ]
            }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            yaml.dump(openapi_spec, f, default_flow_style=False)
