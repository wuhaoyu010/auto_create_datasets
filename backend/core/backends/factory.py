# backend/core/backends/factory.py
import yaml
import os
from typing import Dict, Any
from .base import ModelBackend
from .local_backend import LocalBackend
from .remote_backend import RemoteBackend
from .device_pool import DevicePool

def create_backend(config_path: str = "config/config.yaml") -> ModelBackend:
    """根据配置创建后端实例"""
    # 确定配置文件的完整路径
    if not os.path.isabs(config_path):
        # 如果是相对路径，从 backend 目录开始查找
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        config_path = os.path.join(backend_dir, config_path)

    with open(config_path, encoding='utf-8') as f:
        config = yaml.safe_load(f)

    backend_type = config["backend"]["type"]

    if backend_type == "local":
        device_pool = DevicePool(
            config["backend"]["local"]["gpu_ids"],
            config["backend"]["local"]["max_memory_per_gpu"]
        )
        return LocalBackend(device_pool, config)

    elif backend_type == "remote":
        return RemoteBackend(
            config["backend"]["remote"]["endpoints"],
            config["backend"]["remote"]["auth"]
        )

    else:
        raise ValueError(f"Unknown backend type: {backend_type}")