# backend/core/plugins/label_generator.py
from __future__ import annotations
from typing import Dict, Any, List, Optional
import numpy as np
import json
import io
from PIL import Image
from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend
from core.utils.storage import MinIOStorage


class LabelGeneratorPlugin(PluginBase):
    """标注生成插件（纯逻辑，无模型）"""

    plugin_type = "label"
    plugin_name = "label_generator"
    supported_templates = ["smoking", "smoke", "phone", "repair_edge"]

    # 类别到 class_id 的映射
    CATEGORY_MAP = {
        "smoking": 0,
        "smoke": 1,
        "phone": 2
    }

    def __init__(self, storage: Optional[MinIOStorage] = None):
        """初始化插件，可选传入 MinIOStorage 实例"""
        self.storage = storage

    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在"""
        missing_fields = []
        error_message = None

        # 检查最终合成图引用
        fuse = context.get("fuse")
        if not fuse or not fuse.get("image_ref"):
            missing_fields.append("fuse.image_ref")

        # 检查精确 mask 引用（来自 N3 composed_mask）
        compose = context.get("compose")
        if not compose or not compose.get("mask_ref"):
            missing_fields.append("compose.mask_ref")

        # 检查模板配置（获取 category）
        template = context.template
        if not template:
            missing_fields.append("template")

        valid = len(missing_fields) == 0
        if not valid:
            error_message = f"Missing required fields: {', '.join(missing_fields)}"

        return ValidationResult(
            valid=valid,
            missing_fields=missing_fields,
            error_message=error_message
        )

    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """执行标注生成逻辑"""
        try:
            # 获取合成图信息
            fuse = context.get("fuse")
            compose = context.get("compose")

            # 获取 mask 数据（从 MinIO 加载或直接使用内存数据）
            mask_data = compose.get("mask_data")
            if mask_data is None and compose.get("mask_ref") and self.storage:
                # 从 MinIO 加载 mask
                mask_bytes = self.storage.load_image(compose["mask_ref"])
                # 将 bytes 转换为 numpy array（假设是 PNG 格式）
                from PIL import Image
                mask_image = Image.open(io.BytesIO(mask_bytes))
                mask_data = np.array(mask_image)

            if mask_data is None:
                return PluginResult(
                    success=False,
                    error="Mask data not available. Please load mask from storage or provide mask_data."
                )

            # 从 mask 计算 bbox
            bbox = self._calculate_bbox_from_mask(mask_data)

            # 从模板获取 category
            category = self._get_category_from_template(context)
            class_id = self.CATEGORY_MAP.get(category, 0)

            # 构建图像元数据
            image_meta = {
                "id": context.task_id,
                "width": mask_data.shape[1] if mask_data.ndim >= 2 else 0,
                "height": mask_data.shape[0] if mask_data.ndim >= 2 else 0,
                "filename": fuse.get("image_ref", "").split("/")[-1] if fuse.get("image_ref") else "unknown.jpg"
            }

            # 构建对象列表
            objects = [
                {
                    "class_id": class_id,
                    "bbox": bbox,
                    "category": category
                }
            ]

            # 调用 backend.label() 生成标注
            yolo_content, coco_content = backend.label(image_meta, objects)

            # 保存标注文件到 MinIO（如果 storage 可用）
            yolo_ref = None
            coco_ref = None
            if self.storage:
                yolo_ref = self.storage.save_annotation(context.task_id, "yolo", yolo_content)
                coco_ref = self.storage.save_annotation(context.task_id, "coco", coco_content)

            return PluginResult(
                success=True,
                data={
                    "yolo_content": yolo_content,
                    "coco_content": coco_content,
                    "yolo_ref": yolo_ref,
                    "coco_ref": coco_ref,
                    "image_meta": image_meta,
                    "objects": objects
                }
            )

        except Exception as e:
            return PluginResult(
                success=False,
                error=f"Label generation failed: {str(e)}"
            )

    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将标注引用写入 Context"""
        if result.success and result.data:
            # 将标注引用写入 Context["label"]
            label_data = {
                "yolo_ref": result.data.get("yolo_ref"),
                "coco_ref": result.data.get("coco_ref"),
                "yolo_content": result.data.get("yolo_content"),
                "coco_content": result.data.get("coco_content")
            }
            context.update("label", label_data)

        return context

    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """标注插件无 fallback，失败则任务失败"""
        raise NotImplementedError("LabelGeneratorPlugin does not support fallback")

    def _calculate_bbox_from_mask(self, mask: np.ndarray) -> List[int]:
        """从 mask 计算边界框

        Args:
            mask: 二值 mask 或灰度 mask（非零区域为对象）

        Returns:
            bbox: [x_min, y_min, width, height]
        """
        # 确保 mask 是 2D
        if mask.ndim > 2:
            # 如果是多通道，取第一通道或转换为灰度
            mask = mask[:, :, 0] if mask.shape[2] <= 3 else mask.mean(axis=2)

        # 找到非零像素的位置
        rows = np.any(mask > 0, axis=1)
        cols = np.any(mask > 0, axis=0)

        if not rows.any() or not cols.any():
            # 如果 mask 全为 0，返回空 bbox
            return [0, 0, 0, 0]

        y_min, y_max = np.where(rows)[0][[0, -1]]
        x_min, x_max = np.where(cols)[0][[0, -1]]

        # 计算宽度和高度
        width = x_max - x_min + 1
        height = y_max - y_min + 1

        return [int(x_min), int(y_min), int(width), int(height)]

    def _get_category_from_template(self, context: Context) -> str:
        """从模板配置获取 category

        Args:
            context: Context 对象

        Returns:
            category: 类别名称（如 "smoking", "smoke"）
        """
        # 从模板名称推断 category
        template_name = context.template

        # 如果模板名直接对应 category，直接返回
        if template_name in self.CATEGORY_MAP:
            return template_name

        # 否则，尝试从 Context 的 object 字段获取
        obj = context.get("object")
        if obj and obj.get("category"):
            return obj["category"]

        # 默认返回模板名（可能需要后续映射）
        return template_name