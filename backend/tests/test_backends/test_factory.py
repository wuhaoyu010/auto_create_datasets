# backend/tests/test_backends/test_factory.py
import pytest
import os
import yaml
import tempfile
from core.backends.factory import create_backend
from core.backends.local_backend import LocalBackend
from core.backends.remote_backend import RemoteBackend

def test_factory_creates_local_backend():
    """测试工厂创建 LocalBackend"""
    backend = create_backend("config/config.yaml")
    assert isinstance(backend, LocalBackend)

def test_factory_creates_remote_backend():
    """测试工厂创建 RemoteBackend"""
    # 临时修改配置
    config = yaml.safe_load(open("config/config.yaml", encoding='utf-8'))
    config["backend"]["type"] = "remote"

    # 创建临时配置文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        yaml.dump(config, f)
        temp_config_path = f.name

    try:
        backend = create_backend(temp_config_path)
        assert isinstance(backend, RemoteBackend)
    finally:
        # 清理临时文件
        if os.path.exists(temp_config_path):
            os.remove(temp_config_path)

def test_factory_raises_error_for_unknown_backend():
    """测试工厂对未知后端类型抛出错误"""
    config = yaml.safe_load(open("config/config.yaml", encoding='utf-8'))
    config["backend"]["type"] = "unknown"

    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        yaml.dump(config, f)
        temp_config_path = f.name

    try:
        with pytest.raises(ValueError, match="Unknown backend type"):
            create_backend(temp_config_path)
    finally:
        if os.path.exists(temp_config_path):
            os.remove(temp_config_path)