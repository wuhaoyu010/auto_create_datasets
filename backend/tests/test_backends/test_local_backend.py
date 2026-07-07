# backend/tests/test_backends/test_local_backend.py
import pytest
import numpy as np
import torch
from core.backends.local_backend import LocalBackend
from core.backends.device_pool import DevicePool

def test_device_pool_allocate():
    """测试 DevicePool 的 allocate 方法"""
    # 使用 CPU 设备进行测试，避免需要 GPU
    pool = DevicePool([0], 0.8)
    # 在没有 GPU 的环境中，修改 devices 列表以使用 CPU
    pool.devices = [torch.device("cpu")]

    device = pool.allocate("test_model", 1.0)
    assert device.type == "cpu" or device.type == "cuda"

def test_device_pool_unload():
    """测试 DevicePool 的 unload 方法"""
    pool = DevicePool([0], 0.8)
    pool.devices = [torch.device("cpu")]

    pool.allocate("test_model", 1.0)
    pool.unload("test_model")

    assert "test_model" not in pool.loaded_models
    assert "test_model" not in pool.lru_order

def test_local_backend_label():
    """测试 LocalBackend 的 label 方法"""
    pool = DevicePool([0], 0.8)
    pool.devices = [torch.device("cpu")]
    backend = LocalBackend(pool, {})

    image_meta = {"id": 1, "width": 1920, "height": 1080, "filename": "test.jpg"}
    objects = [{"class_id": 0, "bbox": [100, 200, 50, 60]}]

    yolo, coco = backend.label(image_meta, objects)

    assert "0" in yolo  # class_id
    assert "annotations" in coco

    # 验证 COCO 格式
    import json
    coco_dict = json.loads(coco)
    assert len(coco_dict["annotations"]) == 1
    assert coco_dict["annotations"][0]["category_id"] == 0