# backend/tests/test_plugins/test_label.py
import pytest
import numpy as np
from unittest.mock import Mock, MagicMock
from core.plugins.label_generator import LabelGeneratorPlugin
from core.plugins.base import ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend
from core.backends.local_backend import LocalBackend
from core.backends.device_pool import DevicePool


class TestLabelGeneratorPlugin:
    """测试 LabelGeneratorPlugin"""

    def test_plugin_properties(self):
        """测试插件基本属性"""
        plugin = LabelGeneratorPlugin()

        assert plugin.plugin_type == "label"
        assert plugin.plugin_name == "label_generator"
        assert "smoking" in plugin.supported_templates
        assert "smoke" in plugin.supported_templates
        assert plugin.CATEGORY_MAP == {
            "smoking": 0,
            "smoke": 1,
            "phone": 2
        }

    def test_validate_input_success(self):
        """测试输入验证成功"""
        plugin = LabelGeneratorPlugin()
        context = Context("task_001", "smoking")

        # 设置必需字段
        context.update("fuse", {"image_ref": "minio://results/task_001/final.jpg"})
        context.update("compose", {"mask_ref": "minio://results/task_001/mask.png"})

        result = plugin.validate_input(context)

        assert result.valid is True
        assert len(result.missing_fields) == 0
        assert result.error_message is None

    def test_validate_input_missing_fields(self):
        """测试输入验证失败（缺少字段）"""
        plugin = LabelGeneratorPlugin()
        context = Context("task_001", "smoking")

        # 缺少必需字段
        result = plugin.validate_input(context)

        assert result.valid is False
        assert "fuse.image_ref" in result.missing_fields
        assert "compose.mask_ref" in result.missing_fields
        assert result.error_message is not None

    def test_calculate_bbox_from_mask(self):
        """测试从 mask 计算 bbox"""
        plugin = LabelGeneratorPlugin()

        # 创建测试 mask（100x100，对象在中心 30x30 区域）
        mask = np.zeros((100, 100), dtype=np.uint8)
        mask[35:65, 35:65] = 255  # 对象区域

        bbox = plugin._calculate_bbox_from_mask(mask)

        # 验证 bbox: [x_min, y_min, width, height]
        assert bbox == [35, 35, 30, 30]

    def test_calculate_bbox_from_empty_mask(self):
        """测试从空 mask 计算 bbox"""
        plugin = LabelGeneratorPlugin()

        # 创建空 mask
        mask = np.zeros((100, 100), dtype=np.uint8)

        bbox = plugin._calculate_bbox_from_mask(mask)

        # 应返回空 bbox
        assert bbox == [0, 0, 0, 0]

    def test_calculate_bbox_from_multi_channel_mask(self):
        """测试从多通道 mask 计算 bbox"""
        plugin = LabelGeneratorPlugin()

        # 创建 3 通道 mask
        mask = np.zeros((100, 100, 3), dtype=np.uint8)
        mask[40:60, 40:60, 0] = 255  # 第一通道有对象

        bbox = plugin._calculate_bbox_from_mask(mask)

        # 应正确计算
        assert bbox == [40, 40, 20, 20]

    def test_get_category_from_template(self):
        """测试从模板获取 category"""
        plugin = LabelGeneratorPlugin()

        # 测试直接映射的模板
        context_smoking = Context("task_001", "smoking")
        category = plugin._get_category_from_template(context_smoking)
        assert category == "smoking"

        # 测试其他模板
        context_smoke = Context("task_002", "smoke")
        category = plugin._get_category_from_template(context_smoke)
        assert category == "smoke"

    def test_get_category_from_object_field(self):
        """测试从 object 字段获取 category"""
        plugin = LabelGeneratorPlugin()

        context = Context("task_001", "unknown_template")
        context.update("object", {"category": "phone"})

        category = plugin._get_category_from_template(context)
        assert category == "phone"

    def test_execute_with_mock_backend(self):
        """测试执行逻辑（使用 mock backend）"""
        # 创建 mock backend
        mock_backend = Mock(spec=ModelBackend)
        mock_backend.label = Mock(return_value=(
            "0 0.5 0.5 0.03 0.04",
            '{"images": [{"id": "task_001", "width": 1920, "height": 1080}], "annotations": [{"id": 1, "image_id": "task_001", "category_id": 0, "bbox": [100, 200, 50, 60]}], "categories": [{"id": 0, "name": "smoking"}]}'
        ))

        # 创建插件（不使用 storage）
        plugin = LabelGeneratorPlugin(storage=None)

        # 创建 context
        context = Context("task_001", "smoking")
        context.update("fuse", {"image_ref": "minio://results/task_001/final.jpg"})
        context.update("compose", {
            "mask_ref": "minio://results/task_001/mask.png",
            "mask_data": np.zeros((1080, 1920), dtype=np.uint8)  # 模拟 mask 数据
        })
        # 在 mask 上设置一个对象区域
        context.data["compose"]["mask_data"][200:260, 100:150] = 255

        # 执行
        result = plugin.execute(context, mock_backend)

        # 验证结果
        assert result.success is True
        assert result.data["yolo_content"] is not None
        assert result.data["coco_content"] is not None
        assert result.data["image_meta"]["id"] == "task_001"
        assert len(result.data["objects"]) == 1

    def test_execute_with_local_backend(self):
        """测试执行逻辑（使用 LocalBackend）"""
        # 创建真实 backend
        pool = DevicePool([0], 0.8)
        backend = LocalBackend(pool, {})

        # 创建插件
        plugin = LabelGeneratorPlugin(storage=None)

        # 创建 context
        context = Context("task_001", "smoking")
        context.update("fuse", {"image_ref": "minio://results/task_001/final.jpg"})
        context.update("compose", {
            "mask_ref": "minio://results/task_001/mask.png",
            "mask_data": np.zeros((1080, 1920), dtype=np.uint8)
        })
        # 设置对象区域
        context.data["compose"]["mask_data"][200:260, 100:150] = 255

        # 执行
        result = plugin.execute(context, backend)

        # 验证结果
        assert result.success is True
        assert "0" in result.data["yolo_content"]  # class_id
        assert "annotations" in result.data["coco_content"]

    def test_execute_without_mask_data(self):
        """测试执行失败（无 mask 数据）"""
        mock_backend = Mock(spec=ModelBackend)
        plugin = LabelGeneratorPlugin(storage=None)

        context = Context("task_001", "smoking")
        context.update("fuse", {"image_ref": "minio://results/task_001/final.jpg"})
        context.update("compose", {"mask_ref": "minio://results/task_001/mask.png"})  # 无 mask_data

        result = plugin.execute(context, mock_backend)

        assert result.success is False
        assert "Mask data not available" in result.error

    def test_update_context(self):
        """测试更新 Context"""
        plugin = LabelGeneratorPlugin()
        context = Context("task_001", "smoking")

        # 模拟成功结果
        result = PluginResult(
            success=True,
            data={
                "yolo_ref": "minio://results/task_001/yolo.txt",
                "coco_ref": "minio://results/task_001/coco.json",
                "yolo_content": "0 0.5 0.5 0.03 0.04",
                "coco_content": '{"annotations": []}'
            }
        )

        # 更新 context
        updated_context = plugin.update_context(context, result)

        # 验证更新
        label = updated_context.get("label")
        assert label["yolo_ref"] == "minio://results/task_001/yolo.txt"
        assert label["coco_ref"] == "minio://results/task_001/coco.json"
        assert label["yolo_content"] == "0 0.5 0.5 0.03 0.04"

    def test_fallback_not_supported(self):
        """测试 fallback 不支持"""
        plugin = LabelGeneratorPlugin()
        mock_backend = Mock(spec=ModelBackend)
        context = Context("task_001", "smoking")

        # 应抛出 NotImplementedError
        with pytest.raises(NotImplementedError):
            plugin.fallback(context, mock_backend)

    def test_full_pipeline(self):
        """测试完整流程"""
        # 创建 backend
        pool = DevicePool([0], 0.8)
        backend = LocalBackend(pool, {})

        # 创建插件
        plugin = LabelGeneratorPlugin(storage=None)

        # 创建 context
        context = Context("task_001", "smoking")
        context.update("fuse", {"image_ref": "minio://results/task_001/final.jpg"})
        context.update("compose", {
            "mask_ref": "minio://results/task_001/mask.png",
            "mask_data": np.zeros((1080, 1920), dtype=np.uint8)
        })
        # 设置对象区域（模拟抽烟对象）
        context.data["compose"]["mask_data"][100:200, 50:100] = 255

        # 验证输入
        validation = plugin.validate_input(context)
        assert validation.valid is True

        # 执行
        result = plugin.execute(context, backend)
        assert result.success is True

        # 更新 context
        updated_context = plugin.update_context(context, result)
        label = updated_context.get("label")
        assert label is not None
        assert label["yolo_content"] is not None
        assert label["coco_content"] is not None


def test_label_generator_integration():
    """集成测试：验证标注格式正确性"""
    pool = DevicePool([0], 0.8)
    backend = LocalBackend(pool, {})
    plugin = LabelGeneratorPlugin(storage=None)

    context = Context("test_task", "smoking")
    context.update("fuse", {"image_ref": "test.jpg"})
    context.update("compose", {
        "mask_ref": "mask.png",
        "mask_data": np.zeros((100, 100), dtype=np.uint8)
    })
    # 设置一个对象
    context.data["compose"]["mask_data"][10:30, 20:40] = 255

    result = plugin.execute(context, backend)

    # 验证 YOLO 格式
    yolo_content = result.data["yolo_content"]
    yolo_lines = yolo_content.strip().split('\n')
    assert len(yolo_lines) == 1

    # 验证 YOLO 行格式：class_id x_center y_center width height
    yolo_line = yolo_lines[0]
    parts = yolo_line.split()
    assert len(parts) == 5
    class_id = int(parts[0])
    assert class_id == 0  # smoking

    # 验证归一化坐标
    x_center = float(parts[1])
    y_center = float(parts[2])
    width = float(parts[3])
    height = float(parts[4])
    assert 0 <= x_center <= 1
    assert 0 <= y_center <= 1
    assert 0 <= width <= 1
    assert 0 <= height <= 1

    # 验证 COCO 格式
    coco_content = result.data["coco_content"]
    coco_data = eval(coco_content)  # 使用 eval 因为是字符串
    assert "images" in coco_data
    assert "annotations" in coco_data
    assert "categories" in coco_data
    assert len(coco_data["annotations"]) == 1