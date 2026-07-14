# backend/core/plugins/lama_repair.py
"""LaMa 修补插件 - 用于修边、消除锯齿、补阴影、修复局部背景"""
from __future__ import annotations
from typing import Dict, Any, Optional
import numpy as np

from core.plugins.base import PluginBase, ValidationResult, PluginResult
from core.orchestrator.context import Context
from core.backends.base import ModelBackend


class LaMaRepairPlugin(PluginBase):
    """LaMa 修补插件
    
    功能：
    - 修边、消除锯齿
    - 补阴影
    - 修复局部背景
    
    输入：Context["fuse"]["image_ref"] 或 Context["compose"]["image_ref"]
    输出：Context["final_image_ref"]
    """
    
    plugin_type = "repair"
    plugin_name = "lama_repair"
    supported_templates = ["smoking", "smoke", "general"]  # 支持所有模板
    
    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在
        
        优先检查 fuse.image_ref，如果不存在则检查 compose.image_ref
        """
        missing_fields = []
        
        # 检查 fuse.image_ref
        fuse_data = context.get("fuse")
        has_fuse_image = (
            fuse_data is not None and
            isinstance(fuse_data, dict) and
            fuse_data.get("image_ref") is not None
        )
        
        # 检查 compose.image_ref
        compose_data = context.get("compose")
        has_compose_image = (
            compose_data is not None and
            isinstance(compose_data, dict) and
            compose_data.get("image_ref") is not None
        )
        
        if not has_fuse_image and not has_compose_image:
            missing_fields.append("fuse.image_ref or compose.image_ref")
            return ValidationResult(
                valid=False,
                missing_fields=missing_fields,
                error_message="Neither fuse.image_ref nor compose.image_ref found in context"
            )
        
        return ValidationResult(
            valid=True,
            missing_fields=[]
        )
    
    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """调用 backend.repair() 进行图像修补
        
        Args:
            context: 流水线上下文
            backend: 模型后端
            
        Returns:
            PluginResult: 包含修补后的图像
        """
        try:
            # 获取输入图像（优先 fuse.image_ref）
            image = self._get_input_image(context)
            
            if image is None:
                return PluginResult(
                    success=False,
                    error="No valid input image found in context"
                )
            
            # 调用 backend 修补
            repaired_image = backend.repair(image)
            
            return PluginResult(
                success=True,
                data={
                    "repaired_image": repaired_image,
                    "source": self._get_source_key(context)
                }
            )
            
        except Exception as e:
            return PluginResult(
                success=False,
                error=f"LaMa repair failed: {str(e)}"
            )
    
    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将修补结果写入 Context["final_image_ref"]
        
        Args:
            context: 流水线上下文
            result: 插件执行结果
            
        Returns:
            更新后的 Context
        """
        if result.success and result.data:
            # 将修补后的图像写入 final_image_ref
            context.update("final_image_ref", result.data["repaired_image"])
        
        return context
    
    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """修补失败时的降级策略：保留原始合成图
        
        当修补失败时，将原始输入图像直接作为最终输出
        
        Args:
            context: 流水线上下文
            backend: 模型后端（fallback 时不使用）
            
        Returns:
            PluginResult: 包含原始图像的结果
        """
        try:
            image = self._get_input_image(context)
            
            if image is None:
                return PluginResult(
                    success=False,
                    fallback_used=True,
                    error="Fallback failed: no valid input image found"
                )
            
            # 保留原始图像作为最终输出
            return PluginResult(
                success=True,
                fallback_used=True,
                data={
                    "repaired_image": image,  # 直接使用原图
                    "source": self._get_source_key(context)
                }
            )
            
        except Exception as e:
            return PluginResult(
                success=False,
                fallback_used=True,
                error=f"Fallback failed: {str(e)}"
            )
    
    def _get_input_image(self, context: Context) -> Optional[np.ndarray]:
        """获取输入图像（优先 fuse.image_ref）
        
        Args:
            context: 流水线上下文
            
        Returns:
            输入图像或 None
        """
        # 优先从 fuse 获取
        fuse_data = context.get("fuse")
        if fuse_data and isinstance(fuse_data, dict):
            image = fuse_data.get("image_ref")
            if image is not None:
                return image
        
        # 否则从 compose 获取
        compose_data = context.get("compose")
        if compose_data and isinstance(compose_data, dict):
            image = compose_data.get("image_ref")
            if image is not None:
                return image
        
        return None
    
    def _get_source_key(self, context: Context) -> str:
        """获取输入图像的来源键名
        
        Args:
            context: 流水线上下文
            
        Returns:
            来源键名 ("fuse.image_ref" 或 "compose.image_ref")
        """
        fuse_data = context.get("fuse")
        if fuse_data and isinstance(fuse_data, dict) and fuse_data.get("image_ref") is not None:
            return "fuse.image_ref"
        return "compose.image_ref"