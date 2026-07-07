# backend/tests/test_plugins/test_qwen3vl.py
import pytest
import numpy as np
import io
from PIL import Image
from unittest.mock import Mock, MagicMock, patch
from core.plugins.qwen3vl_review import Qwen3VLReviewPlugin
from core.plugins.base import ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend
from core.utils.storage import MinIOStorage


class MockBackend(ModelBackend):
    """Mock 后端用于测试"""

    def segment(self, image, mask_hint):
        return np.zeros_like(image[:, :, 0])

    def insert(self, background, object, placement, config):
        return background, np.zeros_like(background[:, :, 0])

    def inpaint(self, image, mask, prompt):
        return image

    def repair(self, image):
        return image

    def review(self, image, question):
        # Mock 返回固定审核结果
        return {"score": 0.80, "issues": []}

    def label(self, image_meta, objects):
        return "", ""


class TestQwen3VLReviewPlugin:
    """Qwen3-VL 审核插件测试"""

    @pytest.fixture
    def mock_storage(self):
        """Mock MinIO 存储"""
        storage = Mock(spec=MinIOStorage)

        # 创建一个简单的测试图片（RGB）
        test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        pil_image = Image.fromarray(test_image)
        image_bytes = io.BytesIO()
        pil_image.save(image_bytes, format='PNG')
        image_bytes.seek(0)

        # Mock load_image 返回图片字节
        storage.load_image.return_value = image_bytes.read()

        return storage

    @pytest.fixture
    def mock_backend(self):
        """Mock 模型后端"""
        return MockBackend()

    @pytest.fixture
    def plugin(self, mock_storage):
        """创建插件实例"""
        return Qwen3VLReviewPlugin(storage=mock_storage, threshold=0.75)

    @pytest.fixture
    def valid_context(self):
        """创建有效的 Context"""
        context = Context(
            task_id="test_task_001",
            template="smoking",
            initial_data={
                "fuse": {"image_ref": "minio://results/test_task_001/final.png"},
                "object": {"category": "smoking"}
            }
        )
        return context

    def test_plugin_initialization(self, plugin):
        """测试插件初始化"""
        assert plugin.plugin_type == "review"
        assert plugin.plugin_name == "qwen3vl_review"
        assert plugin.threshold == 0.75
        assert plugin.supported_templates == ["smoking", "smoke", "repair_edge"]

    def test_validate_input_success(self, plugin, valid_context):
        """测试输入验证成功"""
        result = plugin.validate_input(valid_context)
        assert result.valid is True
        assert result.missing_fields == []

    def test_validate_input_missing_fuse(self, plugin):
        """测试缺少 fuse 字段"""
        context = Context(
            task_id="test_task_002",
            template="smoking",
            initial_data={}
        )
        # 手动删除 fuse 字段，模拟缺少的情况
        context.data.pop("fuse", None)
        result = plugin.validate_input(context)
        assert result.valid is False
        assert "fuse" in result.missing_fields
        assert "Context missing 'fuse' field" in result.error_message

    def test_validate_input_missing_image_ref(self, plugin):
        """测试缺少 image_ref"""
        context = Context(
            task_id="test_task_003",
            template="smoking",
            initial_data={
                "fuse": {"image_ref": None}
            }
        )
        result = plugin.validate_input(context)
        assert result.valid is False
        assert "fuse.image_ref" in result.missing_fields

    def test_validate_input_missing_category(self, plugin):
        """测试缺少 category"""
        context = Context(
            task_id="test_task_004",
            template="unknown",
            initial_data={
                "fuse": {"image_ref": "minio://results/test.png"}
            }
        )
        result = plugin.validate_input(context)
        assert result.valid is False
        assert "category" in result.missing_fields

    def test_execute_success_auto_approve(self, plugin, valid_context, mock_backend, mock_storage):
        """测试执行成功且自动通过（score >= threshold）"""
        # Mock backend 返回高分
        mock_backend.review = Mock(return_value={"score": 0.82, "issues": []})

        result = plugin.execute(valid_context, mock_backend)

        assert result.success is True
        assert result.data["score"] == 0.82
        assert result.data["decision"] == "auto_approve"
        assert result.data["threshold"] == 0.75
        assert "Is this a realistic image of smoking? List any artifacts." in result.data["question"]

    def test_execute_success_review_pending(self, plugin, valid_context, mock_backend):
        """测试执行成功但需要人工复核（score < threshold）"""
        # Mock backend 返回低分
        mock_backend.review = Mock(return_value={"score": 0.60, "issues": ["artifact detected"]})

        result = plugin.execute(valid_context, mock_backend)

        assert result.success is True
        assert result.data["score"] == 0.60
        assert result.data["decision"] == "review_pending"
        assert result.data["issues"] == ["artifact detected"]

    def test_execute_with_issues(self, plugin, valid_context, mock_backend):
        """测试执行返回问题列表"""
        mock_backend.review = Mock(return_value={
            "score": 0.70,
            "issues": ["blurry edges", "color mismatch", "lighting artifact"]
        })

        result = plugin.execute(valid_context, mock_backend)

        assert result.success is True
        assert len(result.data["issues"]) == 3
        assert "blurry edges" in result.data["issues"]

    def test_execute_with_template_threshold(self, mock_storage):
        """测试使用模板配置的阈值"""
        plugin = Qwen3VLReviewPlugin(storage=mock_storage, threshold=0.75)

        context = Context(
            task_id="test_task_005",
            template="smoking",
            initial_data={
                "fuse": {"image_ref": "minio://results/test.png"},
                "object": {"category": "smoking"},
                "template_config": {"review_threshold": 0.85}
            }
        )

        mock_backend = MockBackend()
        mock_backend.review = Mock(return_value={"score": 0.80, "issues": []})

        result = plugin.execute(context, mock_backend)

        # 使用模板阈值 0.85，score 0.80 < 0.85，应该进入人工复核
        assert result.data["threshold"] == 0.85
        assert result.data["decision"] == "review_pending"

    def test_execute_failure(self, plugin, valid_context, mock_backend, mock_storage):
        """测试执行失败"""
        # Mock storage 抛出异常
        mock_storage.load_image.side_effect = Exception("Failed to load image")

        result = plugin.execute(valid_context, mock_backend)

        assert result.success is False
        assert "Failed to load image" in result.error

    def test_update_context_success(self, plugin, valid_context, mock_backend):
        """测试更新 Context 成功"""
        result = PluginResult(
            success=True,
            data={
                "score": 0.82,
                "issues": [],
                "decision": "auto_approve",
                "threshold": 0.75,
                "question": "Is this a realistic image of smoking?"
            }
        )

        updated_context = plugin.update_context(valid_context, result)

        review_data = updated_context.get("review")
        assert review_data["score"] == 0.82
        assert review_data["decision"] == "auto_approve"
        assert review_data["threshold"] == 0.75

    def test_update_context_fallback(self, plugin, valid_context):
        """测试更新 Context（fallback 情况）"""
        result = PluginResult(
            success=True,
            fallback_used=True,
            data={
                "score": None,
                "decision": "review_pending"
            }
        )

        updated_context = plugin.update_context(valid_context, result)

        review_data = updated_context.get("review")
        assert review_data["score"] is None
        assert review_data["decision"] == "review_pending"
        assert review_data["fallback_used"] is True

    def test_fallback(self, plugin, valid_context, mock_backend):
        """测试 fallback 降级逻辑"""
        result = plugin.fallback(valid_context, mock_backend)

        assert result.success is True
        assert result.fallback_used is True
        assert result.data["score"] is None
        assert result.data["decision"] == "review_pending"
        assert "Review failed, routing to manual review queue" in result.data["fallback_reason"]

    def test_supports_fallback(self, plugin):
        """测试插件支持 fallback"""
        assert plugin.supports_fallback() is True

    def test_parse_score_from_dict(self, plugin):
        """测试从字典解析评分"""
        review_result = {"score": 0.85, "issues": []}
        score = plugin._parse_score(review_result)
        assert score == 0.85

    def test_parse_score_from_text_format1(self, plugin):
        """测试从文本解析评分（格式1：Score: 0.85）"""
        review_result = {"text": "Score: 0.85, some artifacts detected"}
        score = plugin._parse_score(review_result)
        assert score == 0.85

    def test_parse_score_from_text_format2(self, plugin):
        """测试从文本解析评分（格式2：Realism: 82%）"""
        review_result = {"text": "Realism: 82%, minor issues"}
        score = plugin._parse_score(review_result)
        assert score == 0.82

    def test_parse_score_from_text_format3(self, plugin):
        """测试从文本解析评分（格式3：Rating: 0.90）"""
        review_result = {"text": "Rating: 0.90, excellent quality"}
        score = plugin._parse_score(review_result)
        assert score == 0.90

    def test_parse_score_failure(self, plugin):
        """测试无法解析评分"""
        review_result = {"text": "No score information"}
        score = plugin._parse_score(review_result)
        assert score is None

    def test_get_category_from_object(self, plugin, valid_context):
        """测试从 object 字段获取类别"""
        category = plugin._get_category(valid_context)
        assert category == "smoking"

    def test_get_category_from_template_config(self, plugin):
        """测试从模板配置获取类别"""
        context = Context(
            task_id="test_task_006",
            template="smoking",
            initial_data={
                "fuse": {"image_ref": "minio://results/test.png"},
                "template_config": {"category": "smoke"}
            }
        )
        category = plugin._get_category(context)
        assert category == "smoke"

    def test_get_category_from_template_name(self, plugin):
        """测试从模板名称推断类别"""
        context = Context(
            task_id="test_task_007",
            template="smoke",
            initial_data={
                "fuse": {"image_ref": "minio://results/test.png"}
            }
        )
        category = plugin._get_category(context)
        assert category == "smoke"

    def test_get_threshold_default(self, plugin, valid_context):
        """测试使用默认阈值"""
        threshold = plugin._get_threshold(valid_context)
        assert threshold == 0.75

    def test_get_threshold_from_config(self, plugin):
        """测试从模板配置获取阈值"""
        context = Context(
            task_id="test_task_008",
            template="smoking",
            initial_data={
                "fuse": {"image_ref": "minio://results/test.png"},
                "template_config": {"review_threshold": 0.80}
            }
        )
        threshold = plugin._get_threshold(context)
        assert threshold == 0.80

    def test_full_workflow_auto_approve(self, plugin, valid_context, mock_backend):
        """测试完整工作流（自动通过）"""
        mock_backend.review = Mock(return_value={"score": 0.90, "issues": []})

        # 验证输入
        validation = plugin.validate_input(valid_context)
        assert validation.valid is True

        # 执行审核
        result = plugin.execute(valid_context, mock_backend)
        assert result.success is True
        assert result.data["decision"] == "auto_approve"

        # 更新 Context
        updated_context = plugin.update_context(valid_context, result)
        review_data = updated_context.get("review")
        assert review_data["decision"] == "auto_approve"

    def test_full_workflow_review_pending(self, plugin, valid_context, mock_backend):
        """测试完整工作流（人工复核）"""
        mock_backend.review = Mock(return_value={"score": 0.60, "issues": ["artifact"]})

        # 验证输入
        validation = plugin.validate_input(valid_context)
        assert validation.valid is True

        # 执行审核
        result = plugin.execute(valid_context, mock_backend)
        assert result.success is True
        assert result.data["decision"] == "review_pending"

        # 更新 Context
        updated_context = plugin.update_context(valid_context, result)
        review_data = updated_context.get("review")
        assert review_data["decision"] == "review_pending"

    def test_full_workflow_with_fallback(self, plugin, valid_context, mock_backend, mock_storage):
        """测试完整工作流（fallback）"""
        # Mock 执行失败
        mock_storage.load_image.side_effect = Exception("Image loading failed")

        # 验证输入（应该成功）
        validation = plugin.validate_input(valid_context)
        assert validation.valid is True

        # 执行失败
        result = plugin.execute(valid_context, mock_backend)
        assert result.success is False

        # Fallback
        fallback_result = plugin.fallback(valid_context, mock_backend)
        assert fallback_result.success is True
        assert fallback_result.fallback_used is True

        # 更新 Context
        updated_context = plugin.update_context(valid_context, fallback_result)
        review_data = updated_context.get("review")
        assert review_data["decision"] == "review_pending"
        assert review_data["score"] is None