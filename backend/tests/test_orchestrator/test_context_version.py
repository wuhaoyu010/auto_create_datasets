# backend/tests/test_orchestrator/test_context_version.py
import pytest
from unittest.mock import Mock
from core.orchestrator.context import Context
from core.utils.storage import MinIOStorage

def test_context_save_version():
    storage = Mock(spec=MinIOStorage)
    storage.save_context = Mock(return_value="minio://contexts/task_001/version_1.json")
    
    ctx = Context("task_001", "smoking")
    ctx.update("background", {"image_ref": "..."})
    
    ref = ctx.save_version(storage)
    assert ref == "minio://contexts/task_001/version_1.json"
    assert ctx.data["lineage"]["versions"][1] == ref