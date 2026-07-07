# backend/core/plugins/qwen3vl_review.py
from __future__ import annotations
import re
import numpy as np
from typing import Dict, Any, Optional, TYPE_CHECKING
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend

if TYPE_CHECKING:
    from core.utils.storage import MinIOStorage


class Qwen3VLReviewPlugin(PluginBase):
    """Qwen3-VL 审核插件：审核合成图的真实性"""

    plugin_type = "review"
    plugin_name = "qwen3vl_review"
    supported_templates = ["smoking", "smoke", "repair_edge"]

    def __init__(self, storage: MinIOStorage, threshold: float = 0.75):
        """初始化插件

        Args:
            storage: MinIO 存储实例，用于加载图片
            threshold: 审核阈值，默认 0.75
        """
        self.storage = storage
        self.threshold = threshold

    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在

        Args:
            context: 任务上下文

        Returns:
            ValidationResult: 验证结果
        """
        # 检查 final_image_ref（来自 fuse 节点）
        fuse_data = context.get("fuse")
        if fuse_data is None:
            return ValidationResult(
                valid=False,
                missing_fields=["fuse"],
                error_message="Context missing 'fuse' field"
            )

        image_ref = fuse_data.get("image_ref")
        if not image_ref:
            return ValidationResult(
                valid=False,
                missing_fields=["fuse.image_ref"],
                error_message="Context missing 'fuse.image_ref' field"
            )

        # 检查 category（来自 object 或模板）
        category = self._get_category(context)
        if not category:
            return ValidationResult(
                valid=False,
                missing_fields=["category"],
                error_message="Context missing category information"
            )

        return ValidationResult(
            valid=True,
            missing_fields=[]
        )

    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """执行审核逻辑

        Args:
            context: 任务上下文
            backend: 模型后端

        Returns:
            PluginResult: 执行结果
        """
        try:
            # 获取最终合成图引用
            image_ref = context.get("fuse")["image_ref"]

            # 加载图片
            image_data = self.storage.load_image(image_ref)

            # 将 bytes 转换为 numpy array（假设是 RGB 图片）
            # 注意：实际项目中应该使用 PIL 或 cv2 解码
            # MVP 阶段我们假设图片已经被正确解码
            # 这里使用 mock 数据：创建一个简单的 RGB 图片数组
            # 实际实现中应该使用：np.array(PIL.Image.open(io.BytesIO(image_data)))
            import io
            from PIL import Image
            image = np.array(Image.open(io.BytesIO(image_data)))

            # 获取审核阈值（优先从模板配置，否则使用默认值）
            threshold = self._get_threshold(context)

            # 构造审核问题
            category = self._get_category(context)
            question = f"Is this a realistic image of {category}? List any artifacts."

            # 调用 backend.review 获取审核结果
            review_result = backend.review(image, question)

            # 解析评分
            score = self._parse_score(review_result)
            issues = review_result.get("issues", [])

            # 判断是否自动通过
            if score is not None and score >= threshold:
                decision = "auto_approve"
            else:
                decision = "review_pending"

            # 构造结果数据
            result_data = {
                "score": score,
                "issues": issues,
                "decision": decision,
                "threshold": threshold,
                "question": question
            }

            return PluginResult(
                success=True,
                data=result_data
            )

        except Exception as e:
            return PluginResult(
                success=False,
                error=str(e)
            )

    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将审核结果写入 Context

        Args:
            context: 任务上下文
            result: 执行结果

        Returns:
            Context: 更新后的上下文
        """
        if result.fallback_used:
            # fallback 情况：score=None，自动进人工复核队列
            review_data = {
                "score": None,
                "issues": [],
                "decision": "review_pending",
                "threshold": self.threshold,
                "fallback_used": True
            }
            context.update("review", review_data)
        elif result.success and result.data:
            # 更新 review 字段
            review_data = {
                "score": result.data.get("score"),
                "issues": result.data.get("issues", []),
                "decision": result.data.get("decision"),
                "threshold": result.data.get("threshold"),
                "question": result.data.get("question")
            }
            context.update("review", review_data)

        return context

    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """审核失败的 fallback：返回 score=None，自动进人工复核队列

        Args:
            context: 任务上下文
            backend: 模型后端

        Returns:
            PluginResult: fallback 结果
        """
        # fallback 不需要调用模型，直接返回人工复核状态
        return PluginResult(
            success=True,
            fallback_used=True,
            data={
                "score": None,
                "issues": [],
                "decision": "review_pending",
                "threshold": self.threshold,
                "fallback_reason": "Review failed, routing to manual review queue"
            }
        )

    def supports_fallback(self) -> bool:
        """插件支持 fallback"""
        return True

    def _get_category(self, context: Context) -> Optional[str]:
        """从 Context 获取类别信息

        Args:
            context: 任务上下文

        Returns:
            Optional[str]: 类别名称
        """
        # 优先从 object 字段获取
        object_data = context.get("object")
        if object_data and object_data.get("category"):
            return object_data["category"]

        # 其次从模板配置获取（如果有）
        template_config = context.get("template_config")
        if template_config and template_config.get("category"):
            return template_config["category"]

        # 最后从 context.template 推断（简单匹配）
        template_name = context.template
        if template_name in ["smoking", "smoke", "repair_edge"]:
            return template_name

        return None

    def _get_threshold(self, context: Context) -> float:
        """从 Context 获取审核阈值

        Args:
            context: 任务上下文

        Returns:
            float: 审核阈值
        """
        # 优先从模板配置获取
        template_config = context.get("template_config")
        if template_config and template_config.get("review_threshold"):
            return template_config["review_threshold"]

        # 否则使用默认值
        return self.threshold

    def _parse_score(self, review_result: Dict[str, Any]) -> Optional[float]:
        """从审核结果解析评分

        Args:
            review_result: backend.review 返回的结果

        Returns:
            Optional[float]: 解析出的评分，如果无法解析则返回 None
        """
        # 如果 backend 直接返回了 score，直接使用
        if "score" in review_result:
            score = review_result["score"]
            if isinstance(score, (int, float)):
                return float(score)

        # 如果 score 在文本输出中，尝试解析
        # 示例格式："Score: 0.85" 或 "Realism: 82%"
        text_output = review_result.get("text", "")
        if text_output:
            # 尝试匹配多种格式
            patterns = [
                r"score[:\s]+([0-9.]+)",
                r"realism[:\s]+([0-9]+)%",
                r"rating[:\s]+([0-9.]+)"
            ]

            for pattern in patterns:
                match = re.search(pattern, text_output, re.IGNORECASE)
                if match:
                    score_str = match.group(1)
                    try:
                        score = float(score_str)
                        # 如果是百分比格式（如 82），转换为 0.82
                        if "%" in text_output and score > 1:
                            score = score / 100.0
                        return score
                    except ValueError:
                        continue

        # 无法解析评分
        return None