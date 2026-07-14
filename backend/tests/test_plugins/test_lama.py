# backend/tests/test_plugins/test_lama.py
"""LaMa 修补插件单元测试"""
import pytest
import numpy as np
from unittest.mock import Mock, MagicMock

from core.plugins.lama_repair import LaMaRepairPlugin
from core.plugins.base import ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


@pytest.fixture
def mock_backend():
    """创建 mock backend，repair 方法返回原图"""
    backend = Mock(spec=ModelBackend)
    # repair 方法返回原图（模拟修补）
    backend.repair = Mock(side_effect=lambda image: image)
    return backend


@pytest.fixture
def plugin():
    """创建 LaMa 修补插件实例"""
    return LaMaRepairPlugin()


@pytest.fixture
def sample_image():
    """创建测试图像 (100x100 RGB)"""
    return np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)


class TestLaMaRepairPluginValidation:
    """测试 validate_input 方法"""
    
    def test_validate_input_with_fuse_image(self, plugin):
        """测试有 fuse.image_ref 时的验证"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": np.zeros((100, 100, 3))})
        
        result = plugin.validate_input(context)
        
        assert result.valid is True
        assert result.missing_fields == []
        assert result.error_message is None
    
    def test_validate_input_with_compose_image(self, plugin):
        """测试有 compose.image_ref 时的验证"""
        context = Context(task_id="test-001", template="smoking")
        context.update("compose", {"image_ref": np.zeros((100, 100, 3))})
        
        result = plugin.validate_input(context)
        
        assert result.valid is True
        assert result.missing_fields == []
    
    def test_validate_input_with_both_images(self, plugin):
        """测试同时有 fuse 和 compose 时的验证（优先 fuse）"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": np.zeros((100, 100, 3))})
        context.update("compose", {"image_ref": np.zeros((50, 50, 3))})
        
        result = plugin.validate_input(context)
        
        assert result.valid is True
    
    def test_validate_input_without_images(self, plugin):
        """测试没有图像时的验证失败"""
        context = Context(task_id="test-001", template="smoking")
        
        result = plugin.validate_input(context)
        
        assert result.valid is False
        assert "fuse.image_ref or compose.image_ref" in result.missing_fields
        assert "Neither fuse.image_ref nor compose.image_ref" in result.error_message
    
    def test_validate_input_with_none_image_ref(self, plugin):
        """测试 image_ref 为 None 时的验证失败"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": None})
        
        result = plugin.validate_input(context)
        
        assert result.valid is False


class TestLaMaRepairPluginExecution:
    """测试 execute 方法"""
    
    def test_execute_with_fuse_image(self, plugin, mock_backend, sample_image):
        """测试从 fuse 获取图像并执行修补"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": sample_image})
        
        result = plugin.execute(context, mock_backend)
        
        assert result.success is True
        assert "repaired_image" in result.data
        assert result.data["source"] == "fuse.image_ref"
        mock_backend.repair.assert_called_once_with(sample_image)
    
    def test_execute_with_compose_image(self, plugin, mock_backend, sample_image):
        """测试从 compose 获取图像并执行修补"""
        context = Context(task_id="test-001", template="smoking")
        context.update("compose", {"image_ref": sample_image})
        
        result = plugin.execute(context, mock_backend)
        
        assert result.success is True
        assert result.data["source"] == "compose.image_ref"
        mock_backend.repair.assert_called_once_with(sample_image)
    
    def test_execute_prioritizes_fuse_over_compose(self, plugin, mock_backend, sample_image):
        """测试优先从 fuse 获取图像"""
        fuse_image = np.zeros((100, 100, 3), dtype=np.uint8)
        compose_image = np.ones((100, 100, 3), dtype=np.uint8) * 255
        
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": fuse_image})
        context.update("compose", {"image_ref": compose_image})
        
        result = plugin.execute(context, mock_backend)
        
        assert result.success is True
        assert result.data["source"] == "fuse.image_ref"
        mock_backend.repair.assert_called_once_with(fuse_image)
    
    def test_execute_without_valid_image(self, plugin, mock_backend):
        """测试没有有效图像时执行失败"""
        context = Context(task_id="test-001", template="smoking")
        
        result = plugin.execute(context, mock_backend)
        
        assert result.success is False
        assert "No valid input image found" in result.error
        mock_backend.repair.assert_not_called()
    
    def test_execute_with_backend_error(self, plugin, mock_backend, sample_image):
        """测试 backend.repair 抛出异常时的处理"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": sample_image})
        
        # mock backend 抛出异常
        mock_backend.repair.side_effect = RuntimeError("Model not loaded")
        
        result = plugin.execute(context, mock_backend)
        
        assert result.success is False
        assert "LaMa repair failed" in result.error
        assert "Model not loaded" in result.error


class TestLaMaRepairPluginUpdateContext:
    """测试 update_context 方法"""
    
    def test_update_context_success(self, plugin, sample_image):
        """测试成功时更新 context"""
        context = Context(task_id="test-001", template="smoking")
        result = PluginResult(
            success=True,
            data={
                "repaired_image": sample_image,
                "source": "fuse.image_ref"
            }
        )
        
        updated_context = plugin.update_context(context, result)
        
        assert updated_context.get("final_image_ref") is sample_image
        assert updated_context.version > context.version - 1  # version 应该增加
    
    def test_update_context_failure(self, plugin):
        """测试失败时不更新 context"""
        context = Context(task_id="test-001", template="smoking")
        result = PluginResult(
            success=False,
            error="Some error"
        )
        
        updated_context = plugin.update_context(context, result)
        
        assert updated_context.get("final_image_ref") is None


class TestLaMaRepairPluginFallback:
    """测试 fallback 方法"""
    
    def test_fallback_with_fuse_image(self, plugin, mock_backend, sample_image):
        """测试 fallback 从 fuse 获取图像"""
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": sample_image})
        
        result = plugin.fallback(context, mock_backend)
        
        assert result.success is True
        assert result.fallback_used is True
        assert "repaired_image" in result.data
        # fallback 应该返回原图
        np.testing.assert_array_equal(result.data["repaired_image"], sample_image)
        # fallback 不应该调用 backend.repair
        mock_backend.repair.assert_not_called()
    
    def test_fallback_with_compose_image(self, plugin, mock_backend, sample_image):
        """测试 fallback 从 compose 获取图像"""
        context = Context(task_id="test-001", template="smoking")
        context.update("compose", {"image_ref": sample_image})
        
        result = plugin.fallback(context, mock_backend)
        
        assert result.success is True
        assert result.fallback_used is True
        np.testing.assert_array_equal(result.data["repaired_image"], sample_image)
    
    def test_fallback_without_valid_image(self, plugin, mock_backend):
        """测试没有有效图像时 fallback 失败"""
        context = Context(task_id="test-001", template="smoking")
        
        result = plugin.fallback(context, mock_backend)
        
        assert result.success is False
        assert result.fallback_used is True
        assert "Fallback failed" in result.error


class TestLaMaRepairPluginIntegration:
    """集成测试：完整流程"""
    
    def test_full_workflow_success(self, plugin, mock_backend, sample_image):
        """测试完整的成功流程"""
        # 1. 创建 context
        context = Context(task_id="test-001", template="smoking")
        context.update("fuse", {"image_ref": sample_image})
        
        # 2. 验证输入
        validation = plugin.validate_input(context)
        assert validation.valid is True
        
        # 3. 执行修补
        result = plugin.execute(context, mock_backend)
        assert result.success is True
        
        # 4. 更新 context
        updated_context = plugin.update_context(context, result)
        assert updated_context.get("final_image_ref") is not None
    
    def test_full_workflow_with_fallback(self, plugin, sample_image):
        """测试使用 fallback 的完整流程"""
        # 1. 创建 context
        context = Context(task_id="test-001", template="smoking")
        context.update("compose", {"image_ref": sample_image})
        
        # 2. 验证输入
        validation = plugin.validate_input(context)
        assert validation.valid is True
        
        # 3. 创建失败的 backend
        failing_backend = Mock(spec=ModelBackend)
        failing_backend.repair.side_effect = RuntimeError("Model error")
        
        # 4. 执行修补失败
        result = plugin.execute(context, failing_backend)
        assert result.success is False
        
        # 5. 使用 fallback
        fallback_result = plugin.fallback(context, failing_backend)
        assert fallback_result.success is True
        assert fallback_result.fallback_used is True
        
        # 6. 更新 context
        updated_context = plugin.update_context(context, fallback_result)
        # fallback 应该将原图写入 final_image_ref
        np.testing.assert_array_equal(
            updated_context.get("final_image_ref"),
            sample_image
        )


class TestLaMaRepairPluginAttributes:
    """测试插件属性"""
    
    def test_plugin_type(self, plugin):
        """测试插件类型"""
        assert plugin.plugin_type == "repair"
    
    def test_plugin_name(self, plugin):
        """测试插件名称"""
        assert plugin.plugin_name == "lama_repair"
    
    def test_supported_templates(self, plugin):
        """测试支持的模板"""
        assert "smoking" in plugin.supported_templates
        assert "smoke" in plugin.supported_templates
        assert "general" in plugin.supported_templates