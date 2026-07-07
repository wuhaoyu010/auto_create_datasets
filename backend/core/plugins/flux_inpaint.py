# backend/core/plugins/flux_inpaint.py
from __future__ import annotations
from typing import Dict, Any, Optional
import numpy as np
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


class FluxInpaintPlugin(PluginBase):
    """FLUX-ControlNet 局部重绘插件

    在 mask 区域生成火焰/烟雾/跑冒滴漏等异常效果
    """

    plugin_type = "inpaint"
    plugin_name = "flux_inpaint"
    supported_templates = ["smoke", "repair_edge"]

    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在

        必需字段:
        - compose.image_ref: 合成图引用
        - compose.mask_ref: 合成 mask 引用

        Args:
            context: 流水线上下文

        Returns:
            ValidationResult: 验证结果
        """
        missing_fields = []
        error_messages = []

        # 检查 compose 字段
        compose = context.get("compose")
        if compose is None:
            missing_fields.append("compose")
            error_messages.append("Context missing 'compose' field")
            return ValidationResult(
                valid=False,
                missing_fields=missing_fields,
                error_message="; ".join(error_messages)
            )

        # 检查 image_ref
        if not compose.get("image_ref"):
            missing_fields.append("compose.image_ref")
            error_messages.append("Context missing 'compose.image_ref'")

        # 检查 mask_ref
        if not compose.get("mask_ref"):
            missing_fields.append("compose.mask_ref")
            error_messages.append("Context missing 'compose.mask_ref'")

        if missing_fields:
            return ValidationResult(
                valid=False,
                missing_fields=missing_fields,
                error_message="; ".join(error_messages)
            )

        return ValidationResult(valid=True, missing_fields=[])

    def execute(
        self,
        context: Context,
        backend: ModelBackend,
        storage: Optional[Any] = None
    ) -> PluginResult:
        """执行 FLUX 局部重绘

        Args:
            context: 流水线上下文
            backend: 模型后端
            storage: 存储后端（可选，用于加载图像）

        Returns:
            PluginResult: 执行结果
        """
        # 获取模板配置
        template_config = context.data.get("template_config", {})
        skip_inpaint = template_config.get("skip_inpaint", False)

        # 如果模板配置了跳过重绘，则直接返回
        if skip_inpaint:
            return PluginResult(
                success=True,
                skip=True,
                data={"message": "Inpaint skipped due to template config"}
            )

        # 获取 inpaint_prompt
        inpaint_prompt = template_config.get("inpaint_prompt")
        if not inpaint_prompt:
            return PluginResult(
                success=False,
                error="Template config missing 'inpaint_prompt'"
            )

        # 获取 compose 数据
        compose = context.get("compose")

        # 加载图像（如果提供了 storage）
        try:
            if storage:
                # 从存储加载图像
                image = storage.load_image(compose["image_ref"])
                mask = storage.load_image(compose["mask_ref"])
            else:
                # 如果没有 storage，尝试直接使用数据（用于测试）
                image = compose.get("image")
                mask = compose.get("mask")

                if image is None or mask is None:
                    return PluginResult(
                        success=False,
                        error="No storage provided and compose data missing 'image'/'mask' fields"
                    )

            # 确保 mask 是二值的
            if isinstance(mask, np.ndarray) and mask.max() > 1:
                mask = (mask > 127).astype(np.uint8)

            # 调用 backend.inpaint
            inpainted_image = backend.inpaint(image, mask, inpaint_prompt)

            return PluginResult(
                success=True,
                data={
                    "image": inpainted_image,
                    "prompt": inpaint_prompt
                }
            )

        except Exception as e:
            return PluginResult(
                success=False,
                error=f"Inpaint execution failed: {str(e)}"
            )

    def update_context(
        self,
        context: Context,
        result: PluginResult,
        storage: Optional[Any] = None
    ) -> Context:
        """将重绘结果写入 Context

        Args:
            context: 流水线上下文
            result: 插件执行结果
            storage: 存储后端（可选，用于保存图像）

        Returns:
            Context: 更新后的上下文
        """
        if result.skip:
            # 如果跳过，保持原样或返回原 compose 图像
            compose = context.get("compose")
            context.update("fuse", {
                "image_ref": compose.get("image_ref"),
                "skip_reason": "Inpaint node skipped"
            })
            return context

        if not result.success:
            # 失败的情况由 fallback 处理
            return context

        # 保存重绘后的图像
        inpainted_image = result.data.get("image")

        if storage and inpainted_image is not None:
            # 保存到存储
            image_ref = storage.save_image(
                context.task_id,
                "fuse",
                inpainted_image
            )
            context.update("fuse", {
                "image_ref": image_ref,
                "prompt": result.data.get("prompt")
            })
        else:
            # 直接存储图像数据（用于测试）
            context.update("fuse", {
                "image": inpainted_image,
                "prompt": result.data.get("prompt")
            })

        return context

    def fallback(
        self,
        context: Context,
        backend: ModelBackend,
        storage: Optional[Any] = None
    ) -> PluginResult:
        """重绘失败的降级策略：跳过此节点

        Args:
            context: 流水线上下文
            backend: 模型后端
            storage: 存储后端

        Returns:
            PluginResult: 跳过结果
        """
        return PluginResult(
            success=True,
            skip=True,
            fallback_used=True,
            data={"message": "Inpaint failed, skipping node as fallback"}
        )

    def supports_fallback(self) -> bool:
        """支持 fallback"""
        return True