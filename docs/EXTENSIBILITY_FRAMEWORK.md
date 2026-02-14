# Extensibility Framework

## Overview

The system is designed for **easy addition and updates** of new ideas and features through a plugin-based architecture.

## Design Principles

### 1. Plugin System
- **BasePlugin**: Abstract base class for all plugins
- **PluginRegistry**: Central registry for plugins
- **Dynamic Loading**: Load plugins at runtime
- **Hot Reload**: Update plugins without restart

### 2. Strategy Pattern
- **Interfaces**: Define clear interfaces
- **Implementations**: Easy to add new implementations
- **Factory Pattern**: Dynamic creation

### 3. Dependency Injection
- **Loose Coupling**: Components don't depend on concrete implementations
- **Easy Testing**: Mock dependencies
- **Flexible**: Swap implementations easily

## Plugin Types

### 1. Strategy Plugins
**Purpose**: Add new trading strategies

**Example:**
```python
from app.core.extensibility import StrategyPlugin, PluginMetadata, PluginType

class MyCustomStrategy(StrategyPlugin):
    def get_metadata(self):
        return PluginMetadata(
            name="My Custom Strategy",
            version="1.0.0",
            description="Custom strategy description",
            author="Your Name",
            plugin_type=PluginType.STRATEGY
        )
    
    def initialize(self):
        # Initialize strategy
        return True
    
    def calculate_indicators(self, data):
        # Calculate indicators
        return {}
    
    def generate_signals(self, data, indicators):
        # Generate signals
        return []
```

**Registration:**
```python
from app.core.extensibility import plugin_registry
plugin_registry.register(MyCustomStrategy)
```

### 2. Indicator Plugins
**Purpose**: Add new technical indicators

**Example:**
```python
class CustomIndicator(IndicatorPlugin):
    def calculate(self, data):
        # Calculate indicator
        return indicator_series
```

### 3. Broker Plugins
**Purpose**: Add new broker integrations

**Example:**
```python
class NewBrokerPlugin(BaseBroker):
    # Implement BaseBroker interface
    pass
```

### 4. Notification Plugins
**Purpose**: Add new notification channels

**Example:**
```python
class WhatsAppPlugin(NotificationPlugin):
    async def send_notification(self, message):
        # Send WhatsApp message
        pass
```

## Adding New Features

### Step 1: Create Plugin Class

```python
# backend/app/plugins/my_feature.py
from app.core.extensibility import BasePlugin, PluginMetadata, PluginType

class MyFeaturePlugin(BasePlugin):
    def get_metadata(self):
        return PluginMetadata(
            name="My Feature",
            version="1.0.0",
            description="Feature description",
            author="Your Name",
            plugin_type=PluginType.STRATEGY  # or other type
        )
    
    def initialize(self):
        # Initialize feature
        return True
    
    def cleanup(self):
        # Cleanup resources
        pass
```

### Step 2: Register Plugin

```python
# In plugin file or __init__.py
from app.core.extensibility import plugin_registry
plugin_registry.register(MyFeaturePlugin)
```

### Step 3: Load Plugin

```python
# Load plugin
plugin = plugin_registry.load_plugin("MyFeaturePlugin", config={})
```

## Plugin Discovery

### Automatic Discovery

```python
# Load all plugins from a module
plugin_registry.load_from_module("app.plugins.custom_strategies")
```

### Manual Registration

```python
# Register individual plugin
plugin_registry.register(MyStrategy)
```

## Configuration

### Plugin Configuration

```python
config = {
    "param1": "value1",
    "param2": 100
}

plugin = plugin_registry.load_plugin("MyPlugin", config=config)
```

### Environment-Based Loading

```python
# Load plugins based on environment
if settings.DEVELOPMENT:
    plugin_registry.load_from_module("app.plugins.dev_plugins")
else:
    plugin_registry.load_from_module("app.plugins.prod_plugins")
```

## Testing Plugins

### Unit Tests

```python
def test_my_plugin():
    plugin = MyFeaturePlugin(config={})
    assert plugin.initialize() is True
    # Test plugin functionality
```

### Integration Tests

```python
async def test_plugin_integration():
    plugin = plugin_registry.load_plugin("MyPlugin", config={})
    # Test integration with system
```

## Best Practices

### 1. Clear Interfaces
- Define clear interfaces
- Document expected behavior
- Use type hints

### 2. Error Handling
- Handle errors gracefully
- Log errors appropriately
- Don't crash system

### 3. Configuration
- Use configuration files
- Validate configuration
- Provide defaults

### 4. Documentation
- Document plugin purpose
- Provide usage examples
- Include configuration guide

### 5. Versioning
- Version plugins
- Support multiple versions
- Deprecate old versions gracefully

## Example: Adding New Strategy

### 1. Create Strategy File

```python
# backend/app/plugins/rsi_strategy.py
from app.core.extensibility import StrategyPlugin, PluginMetadata, PluginType
from app.strategies.base import Signal
import pandas as pd

class RSIStrategy(StrategyPlugin):
    def get_metadata(self):
        return PluginMetadata(
            name="RSI Strategy",
            version="1.0.0",
            description="RSI-based trading strategy",
            author="Your Name",
            plugin_type=PluginType.STRATEGY
        )
    
    def initialize(self):
        self.rsi_period = self.config.get("rsi_period", 14)
        return True
    
    def calculate_indicators(self, data):
        import pandas_ta as ta
        return {"rsi": ta.rsi(data["close"], length=self.rsi_period)}
    
    def generate_signals(self, data, indicators):
        # Generate signals based on RSI
        return []
```

### 2. Register Strategy

```python
# At end of file
from app.core.extensibility import plugin_registry
plugin_registry.register(RSIStrategy)
```

### 3. Use Strategy

```python
# Load and use strategy
strategy = plugin_registry.load_plugin(
    "RSIStrategy",
    config={"rsi_period": 14}
)
```

## Plugin Lifecycle

1. **Registration**: Plugin registered in registry
2. **Loading**: Plugin loaded with configuration
3. **Initialization**: Plugin initialized
4. **Usage**: Plugin used by system
5. **Cleanup**: Plugin cleaned up when unloaded

## Hot Reload

```python
# Unload old version
plugin_registry.unload_plugin("MyPlugin")

# Load new version
plugin_registry.load_plugin("MyPlugin", config=new_config)
```

## Conclusion

The extensibility framework provides:
- ✅ Easy plugin creation
- ✅ Dynamic loading
- ✅ Hot reload support
- ✅ Clear interfaces
- ✅ Testing support
- ✅ Version management

**Result**: System is easily extensible with new ideas and features!
