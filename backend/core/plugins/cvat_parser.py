# backend/core/plugins/cvat_parser.py
"""
CVAT 数据集解析插件

从 CVAT zip 包中解析标注数据，区分有效标注和误报。
"""
from __future__ import annotations
from typing import Dict, Any, List
import os
import shutil

from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend
from core.utils.cvat_parser import (
    extract_cvat_zip,
    categorize_cvat_images,
    get_annotation_bbox,
    parse_cvat_annotations
)


class CVATParserPlugin(PluginBase):
    """CVAT 数据集解析插件"""

    plugin_type = "input_parser"
    plugin_name = "cvat_parser"
    supported_templates = ["smoking", "smoke", "repair_edge"]  # 支持的模板

    def validate_input(self, context: Context) -> ValidationResult:
        """
        检查 Context 中必需字段是否存在

        Args:
            context: 任务上下文

        Returns:
            ValidationResult: 验证结果
        """
        missing_fields = []
        error_message = None

        # 检查 input 字段是否存在
        if "input" not in context.data:
            missing_fields.append("input")
            error_message = "Context missing 'input' field"
            return ValidationResult(
                valid=False,
                missing_fields=missing_fields,
                error_message=error_message
            )

        # 检查 cvat_zip_ref 字段是否存在
        input_data = context.data["input"]
        if "cvat_zip_ref" not in input_data:
            missing_fields.append("input.cvat_zip_ref")
            error_message = "Context missing 'input.cvat_zip_ref' field"

        # 检查 cvat_zip_ref 是否非空
        if not missing_fields and not input_data.get("cvat_zip_ref"):
            missing_fields.append("input.cvat_zip_ref")
            error_message = "Context 'input.cvat_zip_ref' is empty"

        return ValidationResult(
            valid=len(missing_fields) == 0,
            missing_fields=missing_fields,
            error_message=error_message
        )

    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """
        解析 CVAT zip 包或已解压的目录

        Args:
            context: 任务上下文
            backend: 模型后端（CVAT 解析不需要模型，可以为 None）

        Returns:
            PluginResult: 解析结果
        """
        try:
            # 获取 CVAT zip 路径或已解压的目录路径
            cvat_zip_ref = context.data["input"]["cvat_zip_ref"]

            # 支持已解压的目录（如果路径是目录，直接使用）
            if os.path.isdir(cvat_zip_ref):
                # 直接使用已解压的目录
                temp_dir = cvat_zip_ref
                
                # 读取annotations.xml文件内容
                annotations_xml_path = os.path.join(temp_dir, "annotations.xml")
                with open(annotations_xml_path, 'r', encoding='utf-8') as f:
                    xml_content = f.read()
                
                images = parse_cvat_annotations(xml_content)
            else:
                # 如果是 MinIO 引用，需要下载（这里简化处理，假设是本地路径）
                # TODO: 支持 MinIO 引用下载
                if cvat_zip_ref.startswith("minio://"):
                    raise NotImplementedError("MinIO storage not yet supported")

                # 解压并解析 CVAT zip 包
                temp_dir, images = extract_cvat_zip(cvat_zip_ref)

            try:
                # 分类图片
                valid_images, rejected_images = categorize_cvat_images(images)

                # 构建 valid_items
                valid_items = []
                for image in valid_images:
                    # 为每个标注创建一个 item
                    for annotation in image.annotations:
                        # 获取边界框
                        xtl, ytl, xbr, ybr = get_annotation_bbox(annotation)

                        # 构建图片引用路径
                        image_path = os.path.join(temp_dir, "images", image.name)
                        if not os.path.exists(image_path):
                            # 尝试其他可能的路径
                            image_path = os.path.join(temp_dir, image.name)

                        item = {
                            "image_ref": image_path,
                            "image_name": image.name,
                            "image_width": image.width,
                            "image_height": image.height,
                            "mask": {
                                "type": annotation.annotation_type,
                                "label": annotation.label,
                                "bbox": {
                                    "xtl": xtl,
                                    "ytl": ytl,
                                    "xbr": xbr,
                                    "ybr": ybr
                                },
                                "points": annotation.points if annotation.annotation_type == "polygon" else None,
                                "attributes": annotation.attributes
                            },
                            "category": annotation.label,
                            "image_id": image.image_id
                        }
                        valid_items.append(item)

                # 构建 rejected_items
                rejected_items = []
                for image in rejected_images:
                    rejected_items.append({
                        "image_name": image.name,
                        "image_id": image.image_id,
                        "reason": "no_annotations"
                    })

                return PluginResult(
                    success=True,
                    data={
                        "valid_items": valid_items,
                        "rejected_items": rejected_items,
                        "temp_dir": temp_dir,  # 临时目录路径，后续插件可以使用
                        "total_images": len(images),
                        "valid_count": len(valid_images),
                        "rejected_count": len(rejected_images)
                    }
                )

            except Exception as e:
                # 清理临时目录
                shutil.rmtree(temp_dir, ignore_errors=True)
                raise

        except FileNotFoundError as e:
            return PluginResult(
                success=False,
                error=f"CVAT zip file not found: {str(e)}"
            )
        except Exception as e:
            return PluginResult(
                success=False,
                error=f"CVAT parsing failed: {str(e)}"
            )

    def update_context(self, context: Context, result: PluginResult) -> Context:
        """
        将解析结果写入 Context["parsed"]

        Args:
            context: 任务上下文
            result: 插件执行结果

        Returns:
            Context: 更新后的上下文
        """
        if result.success:
            # 更新 parsed 字段
            parsed_data = {
                "valid_items": result.data["valid_items"],
                "rejected_items": result.data["rejected_items"],
                "temp_dir": result.data.get("temp_dir"),
                "total_images": result.data["total_images"],
                "valid_count": result.data["valid_count"],
                "rejected_count": result.data["rejected_count"]
            }
            context.update("parsed", parsed_data)

            # 更新 lineage
            lineage = context.data.get("lineage", {})
            if "nodes_run" not in lineage:
                lineage["nodes_run"] = []
            lineage["nodes_run"].append({
                "node": "N1",
                "plugin": self.plugin_name,
                "success": True
            })
            context.update("lineage", lineage)
        else:
            # 记录失败
            lineage = context.data.get("lineage", {})
            if "nodes_run" not in lineage:
                lineage["nodes_run"] = []
            lineage["nodes_run"].append({
                "node": "N1",
                "plugin": self.plugin_name,
                "success": False,
                "error": result.error
            })
            context.update("lineage", lineage)

        return context

    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """
        CVAT 解析插件不支持 fallback，解析失败则任务失败

        Args:
            context: 任务上下文
            backend: 模型后端

        Returns:
            PluginResult: 总是抛出异常
        """
        raise NotImplementedError(f"{self.plugin_name} does not support fallback")