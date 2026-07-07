# backend/tests/test_plugins/test_anydoor.py
import pytest
import numpy as np
from unittest.mock import Mock, MagicMock, patch
from core.plugins.anydoor_insert import AnyDoorInsertPlugin
from core.orchestrator.context import Context
from core.plugins.base import PluginResult


class TestAnyDoorInsertPlugin:
    """AnyDoor 插入插件测试"""

    @pytest.fixture
    def plugin(self):
        """创建插件实例"""
        return AnyDoorInsertPlugin()

    @pytest.fixture
    def mock_context(self):
        """创建 mock Context"""
        context = Context(task_id="test_task", template="smoking")
        # 设置背景图和对象图数据
        context.data["background"] = {
            "image_ref": "minio://bucket/background.jpg",
            "image_data": np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8),
            "meta": {}
        }
        context.data["object"] = {
            "png_ref": "minio://bucket/object.png",
            "png_data": np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8),
            "category": "cigarette",
            "pose": None
        }
        return context

    @pytest.fixture
    def mock_backend(self):
        """创建 mock ModelBackend"""
        backend = Mock()
        # Mock insert 方法返回合成图和 mask
        backend.insert.return_value = (
            np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8),  # composed_image
            np.random.randint(0, 255, (480, 640), dtype=np.uint8)      # composed_mask
        )
        return backend

    def test_plugin_attributes(self, plugin):
        """测试插件基本属性"""
        assert plugin.plugin_type == "insert"
        assert plugin.plugin_name == "anydoor_insert"
        assert "smoking" in plugin.supported_templates
        assert "smoke" in plugin.supported_templates
        assert "phone" in plugin.supported_templates

    def test_validate_input_success(self, plugin, mock_context):
        """测试验证输入成功的情况"""
        result = plugin.validate_input(mock_context)
        assert result.valid is True
        assert len(result.missing_fields) == 0
        assert result.error_message is None

    def test_validate_input_missing_background(self, plugin):
        """测试缺少背景图的情况"""
        context = Context(task_id="test_task", template="smoking")
        context.data["background"] = {"image_ref": None}
        context.data["object"] = {"png_ref": "minio://bucket/object.png"}

        result = plugin.validate_input(context)
        assert result.valid is False
        assert "background.image_ref" in result.missing_fields
        assert "Missing required fields" in result.error_message

    def test_validate_input_missing_object(self, plugin):
        """测试缺少对象图的情况"""
        context = Context(task_id="test_task", template="smoking")
        context.data["background"] = {"image_ref": "minio://bucket/background.jpg"}
        context.data["object"] = {"png_ref": None}

        result = plugin.validate_input(context)
        assert result.valid is False
        assert "object.png_ref" in result.missing_fields

    def test_execute_success(self, plugin, mock_context, mock_backend):
        """测试 execute 成功执行"""
        result = plugin.execute(mock_context, mock_backend)

        assert result.success is True
        assert result.data is not None
        assert "composed_image" in result.data
        assert "composed_mask" in result.data
        assert "placement" in result.data

        # 验证 backend.insert 被调用
        mock_backend.insert.assert_called_once()
        call_args = mock_backend.insert.call_args
        assert call_args[1]["background"] is not None
        assert call_args[1]["object"] is not None
        assert "placement" in call_args[1]
        assert "config" in call_args[1]

    def test_execute_missing_image_data(self, plugin, mock_backend):
        """测试缺少图像数据的情况"""
        context = Context(task_id="test_task", template="smoking")
        context.data["background"] = {
            "image_ref": "minio://bucket/background.jpg",
            "image_data": None
        }
        context.data["object"] = {
            "png_ref": "minio://bucket/object.png",
            "png_data": None
        }

        result = plugin.execute(context, mock_backend)
        assert result.success is False
        assert "Image data not loaded" in result.error

    def test_update_context_success(self, plugin, mock_context):
        """测试更新 Context 成功"""
        result = PluginResult(
            success=True,
            data={
                "composed_image": np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8),
                "composed_mask": np.random.randint(0, 255, (480, 640), dtype=np.uint8),
                "placement": {"bbox": [100, 100, 100, 100], "anchor": "center", "scale": 1.0}
            }
        )

        updated_context = plugin.update_context(mock_context, result)

        compose_data = updated_context.get("compose")
        assert compose_data is not None
        assert compose_data["image_data"] is not None
        assert compose_data["mask_data"] is not None
        assert compose_data["placement"] is not None

    def test_update_context_failure(self, plugin, mock_context):
        """测试执行失败时不更新 Context"""
        result = PluginResult(success=False, error="Test error")

        original_version = mock_context.version
        updated_context = plugin.update_context(mock_context, result)

        # 版本不应增加
        assert updated_context.version == original_version
        compose_data = updated_context.get("compose")
        # 应该保持初始值
        assert compose_data["image_ref"] is None
        assert compose_data["mask_ref"] is None

    def test_fallback_success(self, plugin, mock_context, mock_backend):
        """测试 fallback 成功执行"""
        result = plugin.fallback(mock_context, mock_backend)

        assert result.success is True
        assert result.fallback_used is True
        assert result.data is not None
        assert "composed_image" in result.data
        assert "composed_mask" in result.data

    def test_fallback_missing_data(self, plugin, mock_backend):
        """测试 fallback 缺少数据的情况"""
        context = Context(task_id="test_task", template="smoking")
        context.data["background"] = {
            "image_ref": "minio://bucket/background.jpg",
            "image_data": None
        }
        context.data["object"] = {
            "png_ref": "minio://bucket/object.png",
            "png_data": None
        }

        result = plugin.fallback(context, mock_backend)
        assert result.success is False
        assert result.fallback_used is True
        assert "Image data not available" in result.error

    def test_supports_fallback(self, plugin):
        """测试支持 fallback"""
        assert plugin.supports_fallback() is True

    def test_calculate_placement_auto(self, plugin, mock_context):
        """测试自动计算 placement"""
        bg_image = np.zeros((480, 640, 3), dtype=np.uint8)
        obj_image = np.zeros((100, 100, 4), dtype=np.uint8)

        placement = plugin._calculate_placement(mock_context, bg_image, obj_image)

        assert "bbox" in placement
        assert placement["bbox"] == [270, 190, 100, 100]  # 中心位置
        assert placement["anchor"] in ["auto", "center"]
        assert placement["scale"] == 1.0

    def test_calculate_placement_with_bbox(self, plugin, mock_context):
        """测试使用已有 bbox 的情况"""
        bg_image = np.zeros((480, 640, 3), dtype=np.uint8)
        obj_image = np.zeros((100, 100, 4), dtype=np.uint8)

        # 设置已有 bbox
        mock_context.data["placement"] = {
            "bbox": [50, 50, 100, 100]
        }

        placement = plugin._calculate_placement(mock_context, bg_image, obj_image)

        # 应该直接使用已有 bbox
        assert placement["bbox"] == [50, 50, 100, 100]

    def test_calculate_placement_anchor_positions(self, plugin, mock_context):
        """测试不同 anchor 位置的计算"""
        bg_image = np.zeros((480, 640, 3), dtype=np.uint8)
        obj_image = np.zeros((100, 100, 4), dtype=np.uint8)

        # 测试 top-left
        mock_context.data["placement"] = {"anchor": "top-left"}
        placement = plugin._calculate_placement(mock_context, bg_image, obj_image)
        assert placement["bbox"][:2] == [0, 0]

        # 测试 top-right
        mock_context.data["placement"] = {"anchor": "top-right"}
        placement = plugin._calculate_placement(mock_context, bg_image, obj_image)
        assert placement["bbox"][:2] == [540, 0]

        # 测试 bottom-right
        mock_context.data["placement"] = {"anchor": "bottom-right"}
        placement = plugin._calculate_placement(mock_context, bg_image, obj_image)
        assert placement["bbox"][:2] == [540, 380]

    def test_simple_paste_with_alpha(self, plugin):
        """测试带 alpha 通道的简单粘贴"""
        # 创建背景图和带 alpha 的对象图
        background = np.ones((480, 640, 3), dtype=np.uint8) * 255
        object_img = np.zeros((100, 100, 4), dtype=np.uint8)
        object_img[:, :, :3] = 128  # RGB
        object_img[:, :, 3] = 255    # Alpha = 255

        placement = {"bbox": [0, 0, 100, 100], "anchor": "top-left", "scale": 1.0}

        result = plugin._simple_paste(background, object_img, placement)

        # 检查粘贴区域是否被修改
        assert not np.array_equal(result[0:100, 0:100], background[0:100, 0:100])
        # 检查非粘贴区域是否保持不变
        assert np.array_equal(result[200:300, 200:300], background[200:300, 200:300])

    def test_simple_paste_without_alpha(self, plugin):
        """测试不带 alpha 通道的简单粘贴"""
        background = np.ones((480, 640, 3), dtype=np.uint8) * 255
        object_img = np.zeros((100, 100, 3), dtype=np.uint8)
        object_img[:, :] = 128  # RGB only

        placement = {"bbox": [0, 0, 100, 100], "anchor": "top-left", "scale": 1.0}

        result = plugin._simple_paste(background, object_img, placement)

        # 检查粘贴区域是否被修改
        assert np.all(result[0:100, 0:100] == 128)

    def test_create_mask_from_alpha(self, plugin):
        """测试从 alpha 通道创建 mask"""
        object_img = np.zeros((100, 100, 4), dtype=np.uint8)
        object_img[:, :, 3] = 200  # Alpha 值

        placement = {"bbox": [50, 50, 100, 100], "anchor": "center", "scale": 1.0}
        bg_shape = (480, 640, 3)

        mask = plugin._create_mask_from_alpha(object_img, placement, bg_shape)

        # 检查 mask 形状
        assert mask.shape == (480, 640)
        # 检查 alpha 区域
        assert np.all(mask[50:150, 50:150] == 200)
        # 检查非 alpha 区域
        assert np.all(mask[0:50, 0:50] == 0)

    def test_create_mask_without_alpha(self, plugin):
        """测试不带 alpha 时创建矩形 mask"""
        object_img = np.zeros((100, 100, 3), dtype=np.uint8)

        placement = {"bbox": [50, 50, 100, 100], "anchor": "center", "scale": 1.0}
        bg_shape = (480, 640, 3)

        mask = plugin._create_mask_from_alpha(object_img, placement, bg_shape)

        # 检查 mask 形状
        assert mask.shape == (480, 640)
        # 检查矩形区域
        assert np.all(mask[50:150, 50:150] == 255)
        # 检查非矩形区域
        assert np.all(mask[0:50, 0:50] == 0)

    def test_execute_backend_exception(self, plugin, mock_context, mock_backend):
        """测试 backend.insert 抛出异常的情况"""
        mock_backend.insert.side_effect = Exception("Backend error")

        result = plugin.execute(mock_context, mock_backend)

        assert result.success is False
        assert "AnyDoor insertion failed" in result.error

    def test_fallback_backend_exception(self, plugin, mock_context, mock_backend):
        """测试 fallback 过程中抛出异常的情况"""
        # 修改 context 使其触发异常
        mock_context.data["background"]["image_data"] = None

        result = plugin.fallback(mock_context, mock_backend)

        assert result.success is False
        assert result.fallback_used is True
        assert "Image data not available" in result.error