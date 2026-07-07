# backend/tests/test_plugins/test_base.py
import pytest
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context

def test_plugin_base_has_required_methods():
    methods = ["validate_input", "execute", "update_context", "fallback"]
    for method in methods:
        assert hasattr(PluginBase, method)