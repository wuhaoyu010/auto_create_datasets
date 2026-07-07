# backend/core/orchestrator/orchestrator.py
from __future__ import annotations
import yaml
import time
from typing import Dict, Any, List, Callable
from core.orchestrator.context import Context
from core.orchestrator.state_machine import TaskState, NodeState
from core.plugins.base import PluginBase, PluginResult
from core.backends.base import ModelBackend
from core.utils.storage import MinIOStorage
from core.utils.retry import retry

class Orchestrator:
    """编排器：顺序执行节点 + 状态机 + 重试/fallback"""
    
    def __init__(self, backend: ModelBackend, storage: MinIOStorage):
        self.backend = backend
        self.storage = storage
        self.plugins: Dict[str, PluginBase] = {}  # 注册插件
        self.templates: Dict[str, List[str]] = {}  # 模板配置
        
    def register_plugin(self, plugin: PluginBase) -> None:
        """注册插件"""
        self.plugins[plugin.plugin_name] = plugin
        
    def load_template(self, template_name: str, config_path: str) -> None:
        """加载模板配置"""
        with open(config_path) as f:
            config = yaml.safe_load(f)
        self.templates[template_name] = config["nodes"]
        
    def run_task(self, context: Context, template_name: str) -> Context:
        """执行任务"""
        nodes = self.templates.get(template_name)
        if not nodes:
            raise ValueError(f"Template {template_name} not found")
        
        for node_name in nodes:
            plugin = self.plugins.get(node_name)
            if not plugin:
                raise ValueError(f"Plugin {node_name} not found")
            
            result = self.run_node(plugin, context)
            
            if result.success:
                context = plugin.update_context(context, result)
                context.save_version(self.storage)
            elif result.skip:
                continue  # 跳过节点
            elif result.fallback_used:
                context = plugin.update_context(context, result)
                context.save_version(self.storage)
            else:
                raise RuntimeError(f"Node {node_name} failed: {result.error}")
        
        return context
    
    @retry(max_attempts=2, backoff=[10, 30])
    def run_node(self, plugin: PluginBase, context: Context) -> PluginResult:
        """执行单个节点（含重试/fallback）"""
        try:
            # 验证输入
            validation = plugin.validate_input(context)
            if not validation.valid:
                return PluginResult(success=False, error=validation.error_message)
            
            # 执行
            result = plugin.execute(context, self.backend)
            return result
            
        except Exception as e:
            # 尝试 fallback
            if plugin.supports_fallback():
                try:
                    result = plugin.fallback(context, self.backend)
                    result.fallback_used = True
                    return result
                except Exception as fallback_error:
                    return PluginResult(success=False, error=str(fallback_error))
            
            return PluginResult(success=False, error=str(e))