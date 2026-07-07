# backend/tests/test_backends/test_base.py
import pytest
from core.backends.base import ModelBackend

def test_backend_has_all_methods():
    """验证抽象基类定义了所有必需方法"""
    methods = ["segment", "insert", "inpaint", "repair", "review", "label"]
    for method in methods:
        assert hasattr(ModelBackend, method)