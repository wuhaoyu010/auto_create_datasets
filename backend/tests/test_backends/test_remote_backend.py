# backend/tests/test_backends/test_remote_backend.py
import pytest
import numpy as np
from core.backends.remote_backend import RemoteBackend

def test_remote_backend_raises_not_implemented():
    """验证 RemoteBackend 所有方法抛 NotImplementedError"""
    backend = RemoteBackend({}, {})
    image = np.zeros((100, 100, 3))

    # 测试 segment 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.segment(image, image)

    # 测试 insert 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.insert(image, image, {}, {})

    # 测试 inpaint 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.inpaint(image, image, "test prompt")

    # 测试 repair 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.repair(image)

    # 测试 review 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.review(image, "test question")

    # 测试 label 方法
    with pytest.raises(NotImplementedError, match="RemoteBackend not implemented in MVP"):
        backend.label({}, [])