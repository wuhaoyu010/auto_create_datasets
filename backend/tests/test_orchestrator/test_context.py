# backend/tests/test_orchestrator/test_context.py
import pytest
from core.orchestrator.context import Context

def test_context_initialization():
    ctx = Context("task_001", "smoking")
    assert ctx.task_id == "task_001"
    assert ctx.template == "smoking"
    assert ctx.version == 0

def test_context_update():
    ctx = Context("task_001", "smoking")
    ctx.update("background", {"image_ref": "minio://..."})
    assert ctx.data["background"]["image_ref"] == "minio://..."
    assert ctx.version == 1

def test_context_serialization():
    ctx = Context("task_001", "smoking")
    ctx_dict = ctx.to_dict()
    
    restored = Context.from_dict(ctx_dict)
    assert restored.task_id == ctx.task_id
    assert restored.version == ctx.version