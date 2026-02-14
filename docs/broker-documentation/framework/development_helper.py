"""
Development Helper

Helper functions and tools for developers to use during coding
to ensure alignment with API documentation.
"""
from typing import Dict, List, Optional
from pathlib import Path
import json
import re


class DevelopmentHelper:
    """Helper class for developers during coding"""
    
    def __init__(self, docs_dir: Path):
        self.docs_dir = docs_dir
        self.specs_cache: Dict[str, List] = {}
    
    def get_endpoint_info(self, broker: str, endpoint: str) -> Optional[Dict]:
        """Get information about a specific endpoint"""
        endpoints_file = self.docs_dir / broker / "ENDPOINTS.md"
        
        if not endpoints_file.exists():
            return None
        
        with open(endpoints_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find endpoint section - try multiple patterns
        patterns = [
            rf'- `(GET|POST|PUT|DELETE|PATCH)\s+{re.escape(endpoint)}`\s*-\s*(.+?)(?=\n- `|\n##|\Z)',
            rf'`(GET|POST|PUT|DELETE|PATCH)\s+{re.escape(endpoint)}`',
            rf'{re.escape(endpoint)}',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content, re.MULTILINE | re.DOTALL | re.IGNORECASE)
            if match:
                method = match.group(1) if match.lastindex >= 1 else "GET"
                description = match.group(2).strip() if match.lastindex >= 2 else "No description available"
                
                return {
                    "method": method,
                    "endpoint": endpoint,
                    "description": description
                }
        
        return None
    
    def get_parameters_for_endpoint(self, broker: str, endpoint: str) -> List[Dict]:
        """Get required parameters for an endpoint"""
        endpoints_file = self.docs_dir / broker / "ENDPOINTS.md"
        
        if not endpoints_file.exists():
            return []
        
        with open(endpoints_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Find endpoint section
        pattern = rf'- `(GET|POST|PUT|DELETE)\s+{re.escape(endpoint)}`.*?(?=\n- `|\n##|\Z)'
        match = re.search(pattern, content, re.MULTILINE | re.DOTALL)
        
        if not match:
            return []
        
        section = match.group(0)
        
        # Extract parameters
        params = []
        param_pattern = r'- `(\w+)`\s*-\s*(.+?)(?=\n- `|\n\n|\Z)'
        for param_match in re.finditer(param_pattern, section):
            param_name = param_match.group(1)
            param_desc = param_match.group(2).strip()
            
            # Determine if required
            required = "optional" not in param_desc.lower()
            
            params.append({
                "name": param_name,
                "description": param_desc,
                "required": required
            })
        
        return params
    
    def suggest_method_signature(self, broker: str, endpoint: str, method: str) -> str:
        """Suggest method signature based on endpoint"""
        params = self.get_parameters_for_endpoint(broker, endpoint)
        
        # Build signature
        param_list = []
        for param in params:
            param_type = self._infer_type(param["description"])
            if param["required"]:
                param_list.append(f"{param['name']}: {param_type}")
            else:
                param_list.append(f"{param['name']}: Optional[{param_type}] = None")
        
        sig = f"async def {self._endpoint_to_method_name(endpoint)}(self, {', '.join(param_list)}):"
        return sig
    
    def _infer_type(self, description: str) -> str:
        """Infer Python type from description"""
        desc_lower = description.lower()
        if "int" in desc_lower or "quantity" in desc_lower or "count" in desc_lower:
            return "int"
        elif "float" in desc_lower or "price" in desc_lower or "amount" in desc_lower:
            return "float"
        elif "bool" in desc_lower:
            return "bool"
        elif "list" in desc_lower or "array" in desc_lower:
            return "List[str]"
        elif "dict" in desc_lower or "object" in desc_lower:
            return "Dict[str, Any]"
        return "str"
    
    def _endpoint_to_method_name(self, endpoint: str) -> str:
        """Convert endpoint to method name"""
        # Remove leading slash and parameters
        name = endpoint.split('{')[0].strip('/')
        # Replace slashes and hyphens with underscores
        name = name.replace('/', '_').replace('-', '_')
        # Convert to snake_case
        parts = name.split('_')
        return '_'.join(p.lower() for p in parts)
    
    def generate_code_template(self, broker: str, endpoint: str, method: str) -> str:
        """Generate code template for an endpoint"""
        endpoint_info = self.get_endpoint_info(broker, endpoint)
        params = self.get_parameters_for_endpoint(broker, endpoint)
        
        if not endpoint_info:
            return f"# No documentation found for {method} {endpoint}"
        
        template = f'''async def {self._endpoint_to_method_name(endpoint)}(self"""
        {endpoint_info['description']}
        
        Args:
'''
        
        for param in params:
            template += f"            {param['name']}: {self._infer_type(param['description'])} - {param['description']}\n"
        
        template += f'''        
        Returns:
            Response from {method} {endpoint}
        """
        # TODO: Implement based on documentation
        # Endpoint: {method} {endpoint}
        # Documentation: {endpoint_info['description']}
        
        pass
'''
        
        return template
    
    def check_implementation(self, broker: str, code_file: Path) -> Dict:
        """Check if implementation matches documentation"""
        # This would use the AlignmentValidator
        return {
            "status": "pending",
            "message": "Use doc_alignment_framework.py for full analysis"
        }


# Convenience functions for IDE/editor integration
def get_endpoint_docs(broker: str, endpoint: str) -> Optional[str]:
    """Quick lookup for endpoint documentation"""
    helper = DevelopmentHelper(Path(__file__).parent.parent)
    info = helper.get_endpoint_info(broker, endpoint)
    return info["description"] if info else None


def get_endpoint_params(broker: str, endpoint: str) -> List[Dict]:
    """Quick lookup for endpoint parameters"""
    helper = DevelopmentHelper(Path(__file__).parent.parent)
    return helper.get_parameters_for_endpoint(broker, endpoint)


def suggest_signature(broker: str, endpoint: str, method: str) -> str:
    """Get suggested method signature"""
    helper = DevelopmentHelper(Path(__file__).parent.parent)
    return helper.suggest_method_signature(broker, endpoint, method)
