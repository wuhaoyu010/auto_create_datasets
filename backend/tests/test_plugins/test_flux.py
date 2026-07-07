# backend/tests/test_plugins/test_flux.py
import pytest
import numpy as np
from unittest.mock import Mock, MagicMock
from core.plugins.flux_inpaint import FluxInpaintPlugin
from core.plugins.base import ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


class MockBackend(ModelBackend):
    """Mock 模型后端，用于测试"""

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        """模拟分割"""
        return mask_hint

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: dict,
        config: dict
    ):
        """模拟插入"""
        return background, np.zeros_like(background[:, :, 0])

    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        """模拟重绘 - 返回原图（MVP mock）"""
        # 在测试中，可以修改图像以验证调用
        return image.copy()

    def repair(self, image: np.ndarray) -> np.ndarray:
        """模拟修补"""
        return image

    def review(self, image: np.ndarray, question: str) -> dict:
        """模拟审核"""
        return {"score": 0.85, "issues": []}

    def label(self, image_meta: dict, objects: list):
        """模拟标注"""
        return "0 0.5 0.5 0.1 0.1", "{}"


class MockStorage:
    """Mock 存储后端，用于测试"""

    def __init__(self):
        self.saved_images = {}
        self.loaded_images = {}

    def load_image(self, ref: str) -> np.ndarray:
        """模拟加载图像"""
        return self.loaded_images.get(ref, np.zeros((100, 100, 3), dtype=np.uint8))

    def save_image(self, task_id: str, stage: str, image: np.ndarray) -> str:
        """模拟保存图像"""
        ref = f"{task_id}/{stage}/image.png"
        self.saved_images[ref] = image
        return ref


def test_flux_inpaint_plugin_properties():
    """测试插件属性"""
    plugin = FluxInpaintPlugin()

    assert plugin.plugin_type == "inpaint"
    assert plugin.plugin_name == "flux_inpaint"
    assert "smoke" in plugin.supported_templates
    assert "repair_edge" in plugin.supported_templates


def test_validate_input_success():
    """测试 validate_input 成功情况"""
    plugin = FluxInpaintPlugin()
    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png"
            }
        }
    )

    result = plugin.validate_input(context)

    assert result.valid is True
    assert len(result.missing_fields) == 0


def test_validate_input_missing_compose():
    """测试 validate_input 缺少 compose 字段（设置为 None）"""
    plugin = FluxInpaintPlugin()
    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": None  # 明确设置为 None
        }
    )

    result = plugin.validate_input(context)

    assert result.valid is False
    assert "compose" in result.missing_fields


def test_validate_input_missing_image_ref():
    """测试 validate_input 缺少 image_ref"""
    plugin = FluxInpaintPlugin()
    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "mask_ref": "test/mask.png"
            }
        }
    )

    result = plugin.validate_input(context)

    assert result.valid is False
    assert "compose.image_ref" in result.missing_fields


def test_validate_input_missing_mask_ref():
    """测试 validate_input 缺少 mask_ref"""
    plugin = FluxInpaintPlugin()
    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png"
            }
        }
    )

    result = plugin.validate_input(context)

    assert result.valid is False
    assert "compose.mask_ref" in result.missing_fields


def test_execute_skip_inpaint():
    """测试 execute 跳过重绘"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    context = Context(
        task_id="test_task",
        template="smoking",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png"
            },
            "template_config": {
                "skip_inpaint": True
            }
        }
    )

    result = plugin.execute(context, backend)

    assert result.success is True
    assert result.skip is True
    assert "message" in result.data


def test_execute_missing_inpaint_prompt():
    """测试 execute 缺少 inpaint_prompt"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png"
            },
            "template_config": {
                "skip_inpaint": False
                # 缺少 inpaint_prompt
            }
        }
    )

    result = plugin.execute(context, backend)

    assert result.success is False
    assert "inpaint_prompt" in result.error


def test_execute_with_mock_backend():
    """测试 execute 使用 mock backend"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    # 创建测试图像
    test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    test_mask = np.zeros((100, 100), dtype=np.uint8)
    test_mask[20:80, 20:80] = 1

    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png",
                "image": test_image,
                "mask": test_mask
            },
            "template_config": {
                "skip_inpaint": False,
                "inpaint_prompt": "Dense black smoke in industrial transformer"
            }
        }
    )

    result = plugin.execute(context, backend)

    assert result.success is True
    assert "image" in result.data
    assert result.data["prompt"] == "Dense black smoke in industrial transformer"


def test_execute_with_storage():
    """测试 execute 使用存储"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()
    storage = MockStorage()

    # 设置存储中的图像
    test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    test_mask = np.zeros((100, 100), dtype=np.uint8)
    test_mask[20:80, 20:80] = 255  # 使用 255 测试二值化

    storage.loaded_images["test/image.png"] = test_image
    storage.loaded_images["test/mask.png"] = test_mask

    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png"
            },
            "template_config": {
                "skip_inpaint": False,
                "inpaint_prompt": "Dense black smoke in industrial transformer"
            }
        }
    )

    result = plugin.execute(context, backend, storage)

    assert result.success is True
    assert "image" in result.data


def test_execute_handles_exception():
    """测试 execute 处理异常"""
    plugin = FluxInpaintPlugin()

    # 创建会抛出异常的 mock backend
    failing_backend = Mock()
    failing_backend.inpaint.side_effect = RuntimeError("Model error")

    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png",
                "image": np.zeros((100, 100, 3), dtype=np.uint8),
                "mask": np.zeros((100, 100), dtype=np.uint8)
            },
            "template_config": {
                "skip_inpaint": False,
                "inpaint_prompt": "Dense black smoke"
            }
        }
    )

    result = plugin.execute(context, failing_backend)

    assert result.success is False
    assert "Model error" in result.error


def test_update_context_success():
    """测试 update_context 成功情况"""
    plugin = FluxInpaintPlugin()

    test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    result = PluginResult(
        success=True,
        data={
            "image": test_image,
            "prompt": "Dense black smoke"
        }
    )

    context = Context(
        task_id="test_task",
        template="smoke"
    )

    updated_context = plugin.update_context(context, result)

    assert updated_context.get("fuse") is not None
    assert updated_context.get("fuse")["image"] is not None
    assert updated_context.get("fuse")["prompt"] == "Dense black smoke"


def test_update_context_with_storage():
    """测试 update_context 使用存储"""
    plugin = FluxInpaintPlugin()
    storage = MockStorage()

    test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    result = PluginResult(
        success=True,
        data={
            "image": test_image,
            "prompt": "Dense black smoke"
        }
    )

    context = Context(
        task_id="test_task",
        template="smoke"
    )

    updated_context = plugin.update_context(context, result, storage)

    assert updated_context.get("fuse") is not None
    assert "image_ref" in updated_context.get("fuse")
    assert updated_context.get("fuse")["prompt"] == "Dense black smoke"


def test_update_context_skip():
    """测试 update_context 跳过情况"""
    plugin = FluxInpaintPlugin()

    context = Context(
        task_id="test_task",
        template="smoking",
        initial_data={
            "compose": {
                "image_ref": "test/image.png",
                "mask_ref": "test/mask.png"
            }
        }
    )

    result = PluginResult(success=True, skip=True)

    updated_context = plugin.update_context(context, result)

    assert updated_context.get("fuse") is not None
    assert updated_context.get("fuse")["image_ref"] == "test/image.png"
    assert "skip_reason" in updated_context.get("fuse")


def test_update_context_failure():
    """测试 update_context 失败情况"""
    plugin = FluxInpaintPlugin()

    context = Context(
        task_id="test_task",
        template="smoke"
    )

    result = PluginResult(success=False, error="Test error")

    updated_context = plugin.update_context(context, result)

    # 失败时 context 不应更新（fuse 保持初始状态）
    assert updated_context.get("fuse") == {"image_ref": None}


def test_fallback():
    """测试 fallback 方法"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    context = Context(
        task_id="test_task",
        template="smoke"
    )

    result = plugin.fallback(context, backend)

    assert result.success is True
    assert result.skip is True
    assert result.fallback_used is True


def test_supports_fallback():
    """测试 supports_fallback 方法"""
    plugin = FluxInpaintPlugin()

    assert plugin.supports_fallback() is True


def test_integration_skip_workflow():
    """集成测试：跳过重绘的完整工作流"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    # 对象插入类模板（smoking）应该跳过重绘
    context = Context(
        task_id="test_task",
        template="smoking",
        initial_data={
            "compose": {
                "image_ref": "test/composed.png",
                "mask_ref": "test/mask.png"
            },
            "template_config": {
                "skip_inpaint": True,
                "review_threshold": 0.75,
                "inpaint_prompt": None
            }
        }
    )

    # 1. 验证输入
    validation = plugin.validate_input(context)
    assert validation.valid is True

    # 2. 执行（应该跳过）
    result = plugin.execute(context, backend)
    assert result.success is True
    assert result.skip is True

    # 3. 更新 context
    updated_context = plugin.update_context(context, result)
    assert updated_context.get("fuse")["skip_reason"] == "Inpaint node skipped"


def test_integration_inpaint_workflow():
    """集成测试：烟雾生成的完整工作流"""
    plugin = FluxInpaintPlugin()
    backend = MockBackend()

    test_image = np.random.randint(0, 255, (1920, 1080, 3), dtype=np.uint8)
    test_mask = np.zeros((1920, 1080), dtype=np.uint8)
    test_mask[500:700, 800:1200] = 1

    # 烟雾模板应该执行重绘
    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/composed.png",
                "mask_ref": "test/mask.png",
                "image": test_image,
                "mask": test_mask
            },
            "template_config": {
                "skip_inpaint": False,
                "review_threshold": 0.75,
                "inpaint_prompt": "Dense black smoke in industrial transformer, realistic"
            }
        }
    )

    # 1. 验证输入
    validation = plugin.validate_input(context)
    assert validation.valid is True

    # 2. 执行重绘
    result = plugin.execute(context, backend)
    assert result.success is True
    assert result.skip is False
    assert "image" in result.data

    # 3. 更新 context
    updated_context = plugin.update_context(context, result)
    assert updated_context.get("fuse") is not None
    assert updated_context.get("fuse")["image"] is not None


def test_integration_fallback_workflow():
    """集成测试：重绘失败的 fallback 工作流"""
    plugin = FluxInpaintPlugin()

    # 创建会失败的 backend
    failing_backend = Mock()
    failing_backend.inpaint.side_effect = RuntimeError("FLUX model failed")

    context = Context(
        task_id="test_task",
        template="smoke",
        initial_data={
            "compose": {
                "image_ref": "test/composed.png",
                "mask_ref": "test/mask.png",
                "image": np.zeros((100, 100, 3), dtype=np.uint8),
                "mask": np.zeros((100, 100), dtype=np.uint8)
            },
            "template_config": {
                "skip_inpaint": False,
                "inpaint_prompt": "Dense black smoke"
            }
        }
    )

    # 1. 执行失败
    result = plugin.execute(context, failing_backend)
    assert result.success is False

    # 2. 使用 fallback
    fallback_result = plugin.fallback(context, failing_backend)
    assert fallback_result.success is True
    assert fallback_result.skip is True
    assert fallback_result.fallback_used is True

    # 3. 使用 fallback 结果更新 context
    updated_context = plugin.update_context(context, fallback_result)
    assert updated_context.get("fuse")["skip_reason"] == "Inpaint node skipped"