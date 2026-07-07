# backend/core/plugins/base.py
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass
from core.orchestrator.context import Context
from core.backends.base import ModelBackend

@dataclass
class ValidationResult:
    valid: bool
    missing_fields: list
    error_message: Optional[str] = None

@dataclass
class PluginResult:
    success: bool
    skip: bool = False
    fallback_used: bool = False
    error: Optional[str] = None
    data: Dict[str, Any] = None

class PluginBase(ABC):
    """插件抽象基类"""
    
    plugin_type: str  # "input_parser" | "segment" | "insert" | "inpaint" | "repair" | "review" | "label"
    plugin_name: str  # "cvat_parser" | "sam2_segmenter" | ...
    supported_templates: list  # ["smoking", "smoke", ...]
    
    @abstractmethod
    def validate_input(self, context: Context) -> ValidationResult:
        """检查 Context 中必需字段是否存在"""
        pass
    
    @abstractmethod
    def execute(self, context: Context, backend: ModelBackend) -> PluginResult:
        """核心执行逻辑"""
        pass
    
    @abstractmethod
    def update_context(self, context: Context, result: PluginResult) -> Context:
        """将结果写入 Context"""
        pass
    
    def fallback(self, context: Context, backend: ModelBackend) -> PluginResult:
        """可选 fallback，默认抛出 NotImplementedError"""
        raise NotImplementedError(f"{self.plugin_name} does not support fallback")
    
    def supports_fallback(self) -> bool:
        """是否支持 fallback"""
        try:
            # 检查是否实现了 fallback（非默认抛异常版本）
            return True
        except NotImplementedError:
            return False