# backend/tests/test_plugins/test_sam2.py
import pytest
import numpy as np
from unittest.mock import Mock, MagicMock, patch
from PIL import Image
import io

from core.plugins.sam2_segmenter import SAM2SegmenterPlugin
from core.plugins.base import ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


class MockBackend(ModelBackend):
    """Mock backend，segment 方法直接返回输入 mask"""

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        # MVP 阶段：直接返回输入 mask，模拟精细分割
        return mask_hint.copy()

    def insert(self, background: np.ndarray, object: np.ndarray, placement: dict, config: dict):
        return background, np.zeros_like(background)

    def inpaint(self, image: np.ndarray, mask: np.ndarray, prompt: str):
        return image

    def repair(self, image: np.ndarray):
        return image

    def review(self, image: np.ndarray, question: str):
        return {"score": 0.8, "issues": []}

    def label(self, image_meta: dict, objects: list):
        return "", ""


class MockStorage:
    """Mock MinIO storage"""

    def __init__(self):
        self.saved_images = {}

    def save_image(self, bucket: str, object_name: str, image_data: bytes) -> str:
        ref = f"minio://{bucket}/{object_name}"
        self.saved_images[ref] = image_data
        return ref

    def load_image(self, ref: str) -> bytes:
        # 模拟加载：返回一个简单的测试图片
        if ref in self.saved_images:
            return self.saved_images[ref]

        # 根据 ref 判断是 mask 还是 image
        if "mask" in ref:
            # mask: 单通道灰度图
            test_mask = np.zeros((100, 100), dtype=np.uint8)
            test_mask[20:80, 20:80] = 255  # 中间区域为前景
            pil_image = Image.fromarray(test_mask, mode='L')
        else:
            # image: 3通道彩色图
            test_image = np.zeros((100, 100, 3), dtype=np.uint8)
            test_image[:, :] = [255, 0, 0]  # 红色图片
            pil_image = Image.fromarray(test_image)

        buffer = io.BytesIO()
        pil_image.save(buffer, format='PNG')
        return buffer.getvalue()


def create_test_context():
    """创建测试 Context"""
    context = Context(task_id="test_task_001", template="smoking")

    # 模拟 CVAT 解析输出的 valid_items
    valid_items = [
        {
            "image_ref": "minio://datasets/test_image1.png",
            "mask_ref": "minio://datasets/test_mask1.png",
            "category": "smoking"
        }
    ]

    context.update("parsed", {"valid_items": valid_items, "rejected_items": []})
    return context


def test_sam2_plugin_validate_input_success():
    """测试 validate_input 成功场景"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    context = create_test_context()

    result = plugin.validate_input(context)

    assert result.valid == True
    assert result.missing_fields == []


def test_sam2_plugin_validate_input_missing_parsed():
    """测试 validate_input 缺失 parsed 字段"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    context = Context(task_id="test_task_002", template="smoking")

    # Context 初始化时包含 parsed，但设置为 None 来测试缺失
    context.data["parsed"] = None

    result = plugin.validate_input(context)

    assert result.valid == False
    assert "parsed" in result.missing_fields


def test_sam2_plugin_validate_input_missing_valid_items():
    """测试 validate_input 缺失 valid_items"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    context = Context(task_id="test_task_003", template="smoking")
    context.update("parsed", {"rejected_items": []})

    result = plugin.validate_input(context)

    assert result.valid == False
    assert "parsed.valid_items" in result.missing_fields


def test_sam2_plugin_validate_input_missing_item_fields():
    """测试 validate_input 缺失 item 的必需字段"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    context = Context(task_id="test_task_004", template="smoking")

    valid_items = [
        {"image_ref": "minio://datasets/test.png"}  # 缺失 mask_ref 和 category
    ]
    context.update("parsed", {"valid_items": valid_items})

    result = plugin.validate_input(context)

    assert result.valid == False
    assert len(result.missing_fields) > 0


def test_sam2_plugin_execute_success():
    """测试 execute 成功场景"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    backend = MockBackend()
    context = create_test_context()

    result = plugin.execute(context, backend)

    assert result.success == True
    assert "objects" in result.data
    assert len(result.data["objects"]) == 1

    # 检查对象信息
    obj = result.data["objects"][0]
    assert obj["category"] == "smoking"
    assert "png_ref" in obj
    assert obj["png_ref"].startswith("minio://assets/")


def test_sam2_plugin_update_context():
    """测试 update_context 方法"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    backend = MockBackend()
    context = create_test_context()

    # 执行分割
    result = plugin.execute(context, backend)

    # 更新 Context
    updated_context = plugin.update_context(context, result)

    # 检查 Context["objects"] 是否被更新
    objects = updated_context.get("objects")
    assert objects is not None
    assert len(objects) == 1
    assert objects[0]["category"] == "smoking"


def test_sam2_plugin_fallback():
    """测试 fallback 方法"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    backend = MockBackend()
    context = create_test_context()

    # 直接调用 fallback
    result = plugin.fallback(context, backend)

    assert result.success == True
    assert result.fallback_used == True
    assert "objects" in result.data

    # 检查对象标记了 fallback_used
    obj = result.data["objects"][0]
    assert obj["fallback_used"] == True


def test_sam2_plugin_execute_with_fallback_on_failure():
    """测试 execute 遇到异常时触发 fallback"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)

    # 创建一个会抛异常的 backend
    class FailingBackend(ModelBackend):
        def segment(self, image, mask_hint):
            raise RuntimeError("SAM2 failed")

        def insert(self, background, object, placement, config):
            return background, np.zeros_like(background)

        def inpaint(self, image, mask, prompt):
            return image

        def repair(self, image):
            return image

        def review(self, image, question):
            return {"score": 0.8, "issues": []}

        def label(self, image_meta, objects):
            return "", ""

    backend = FailingBackend()
    context = create_test_context()

    result = plugin.execute(context, backend)

    # 应该触发 fallback 并成功
    assert result.success == True
    assert result.fallback_used == True
    assert len(result.data["objects"]) == 1
    assert result.data["objects"][0]["fallback_used"] == True


def test_sam2_plugin_extract_object():
    """测试 _extract_object 方法"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)

    # 创建测试图像和 mask
    test_image = np.zeros((100, 100, 3), dtype=np.uint8)
    test_image[:, :] = [255, 0, 0]  # 红色

    test_mask = np.zeros((100, 100), dtype=np.uint8)
    test_mask[20:80, 20:80] = 255  # 中间区域为前景

    # 提取对象
    png_bytes = plugin._extract_object(test_image, test_mask)

    # 验证输出是 PNG 格式
    assert isinstance(png_bytes, bytes)
    assert len(png_bytes) > 0

    # 解析 PNG 并验证
    pil_image = Image.open(io.BytesIO(png_bytes))
    assert pil_image.mode == 'RGBA'

    # 检查 alpha 通道
    rgba = np.array(pil_image)
    assert rgba[10, 10, 3] == 0  # 背景区域应该是透明
    assert rgba[50, 50, 3] == 255  # 前景区域应该是不透明


def test_sam2_plugin_empty_valid_items():
    """测试空 valid_items 场景"""
    storage = MockStorage()
    plugin = SAM2SegmenterPlugin(storage)
    backend = MockBackend()
    context = Context(task_id="test_task_005", template="smoking")

    # 空的 valid_items
    context.update("parsed", {"valid_items": [], "rejected_items": []})

    # validate_input 应该成功（empty list 也是 valid）
    validation = plugin.validate_input(context)
    assert validation.valid == True

    # execute 应该返回空 objects
    result = plugin.execute(context, backend)
    assert result.success == True
    assert result.data["objects"] == []