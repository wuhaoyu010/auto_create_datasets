# backend/tests/test_orchestrator/test_orchestrator.py
import pytest
from unittest.mock import Mock
from core.orchestrator.orchestrator import Orchestrator
from core.orchestrator.context import Context
from core.plugins.base import PluginBase, PluginResult, ValidationResult

class MockPlugin(PluginBase):
    plugin_type = "test"
    plugin_name = "mock_plugin"
    supported_templates = ["smoking"]
    
    def validate_input(self, context):
        return ValidationResult(valid=True, missing_fields=[])
    
    def execute(self, context, backend):
        return PluginResult(success=True, data={"test": "value"})
    
    def update_context(self, context, result):
        context.update("test", result.data)
        return context

def test_orchestrator_run_task():
    backend = Mock()
    storage = Mock()
    
    orchestrator = Orchestrator(backend, storage)
    orchestrator.register_plugin(MockPlugin())
    orchestrator.load_template("smoking", "core/orchestrator/templates/smoking.yaml")
    
    context = Context("task_001", "smoking")
    result_context = orchestrator.run_task(context, "smoking")
    
    assert result_context.data["test"] == "value"