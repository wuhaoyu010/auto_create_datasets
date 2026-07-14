# backend/core/orchestrator/orchestrator.py
"""
编排器：顺序执行节点 + 状态机 + 重试/fallback（阶段二扩展并行DAG）
"""
from __future__ import annotations
import yaml
import time
import asyncio
import concurrent.futures
from typing import Dict, Any, List, Callable, Optional, Set
from core.orchestrator.context import Context
from core.orchestrator.state_machine import TaskState, NodeState
from core.plugins.base import PluginBase, PluginResult
from core.backends.base import ModelBackend
from core.backends.device_pool import DevicePool
from core.utils.storage import MinIOStorage
from core.utils.retry import retry


class Orchestrator:
    """编排器：顺序执行节点 + 状态机 + 重试/fallback + 并行DAG"""

    def __init__(
        self,
        backend: ModelBackend,
        storage: MinIOStorage,
        device_pool: Optional[DevicePool] = None,
        max_concurrent_nodes: int = 1
    ):
        """
        初始化编排器
        
        Args:
            backend: 模型后端
            storage: 存储服务
            device_pool: 设备池（可选，用于GPU资源管理）
            max_concurrent_nodes: 最大并发节点数（默认1，顺序执行）
        """
        self.backend = backend
        self.storage = storage
        self.device_pool = device_pool
        self.max_concurrent_nodes = max_concurrent_nodes
        self.plugins: Dict[str, PluginBase] = {}  # 注册插件
        self.templates: Dict[str, Any] = {}  # 模板配置（扩展为支持并行组）

    def register_plugin(self, plugin: PluginBase) -> None:
        """注册插件"""
        self.plugins[plugin.plugin_name] = plugin

    def load_template(self, template_name: str, config_path: str) -> None:
        """
        加载模板配置（支持并行组）
        
        Args:
            template_name: 模板名称
            config_path: 配置文件路径
        """
        with open(config_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)
        self.templates[template_name] = config  # 存储完整配置

    def run_task(self, context: Context, template_name: str) -> Context:
        """
        执行任务（顺序执行，向后兼容）
        
        Args:
            context: 任务上下文
            template_name: 模板名称
            
        Returns:
            更新后的上下文
        """
        template = self.templates.get(template_name)
        if not template:
            raise ValueError(f"Template {template_name} not found")

        nodes = template.get("nodes", [])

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

    def run_task_parallel(self, context: Context, template_name: str) -> Context:
        """
        执行任务（并行执行）
        
        Args:
            context: 任务上下文
            template_name: 模板名称
            
        Returns:
            更新后的上下文
        """
        template = self.templates.get(template_name)
        if not template:
            raise ValueError(f"Template {template_name} not found")

        nodes = template.get("nodes", [])
        parallel_groups = template.get("parallel_groups", [])
        dependencies = template.get("dependencies", {})

        # 构建执行计划
        execution_plan = self._build_execution_plan(nodes, parallel_groups, dependencies)

        # 执行并行计划
        for stage in execution_plan:
            if len(stage) == 1:
                # 单节点，顺序执行
                node_name = stage[0]
                plugin = self.plugins.get(node_name)
                if not plugin:
                    raise ValueError(f"Plugin {node_name} not found")

                result = self.run_node(plugin, context)

                if result.success:
                    context = plugin.update_context(context, result)
                    context.save_version(self.storage)
                elif not result.skip and not result.fallback_used:
                    raise RuntimeError(f"Node {node_name} failed: {result.error}")
            else:
                # 多节点，并行执行
                context = self._run_parallel_stage(stage, context)

        return context

    def _build_execution_plan(
        self,
        nodes: List[str],
        parallel_groups: List[List[str]],
        dependencies: Dict[str, List[str]]
    ) -> List[List[str]]:
        """
        构建执行计划（基于DAG依赖）
        
        Args:
            nodes: 节点列表
            parallel_groups: 并行组列表
            dependencies: 依赖关系
            
        Returns:
            执行计划（每个阶段包含可并行执行的节点）
        """
        # MVP阶段：简单实现，将并行组作为一个阶段
        execution_plan = []

        # 构建节点依赖图
        remaining_nodes = set(nodes)

        for parallel_group in parallel_groups:
            # 检查并行组的所有节点是否在依赖之前
            can_parallelize = True
            for node in parallel_group:
                if node in dependencies:
                    # 如果有依赖，检查依赖是否在并行组之前
                    for dep in dependencies[node]:
                        if dep not in remaining_nodes:
                            can_parallelize = False
                            break

            if can_parallelize:
                execution_plan.append(parallel_group)
                for node in parallel_group:
                    remaining_nodes.remove(node)
            else:
                # 不能并行，顺序执行
                for node in parallel_group:
                    execution_plan.append([node])
                    remaining_nodes.remove(node)

        # 剩余节点顺序执行
        for node in remaining_nodes:
            execution_plan.append([node])

        return execution_plan

    def _run_parallel_stage(
        self,
        stage_nodes: List[str],
        context: Context
    ) -> Context:
        """
        执行并行阶段的节点
        
        Args:
            stage_nodes: 并行节点列表
            context: 任务上下文
            
        Returns:
            更新后的上下文
        """
        # 使用线程池实现并行执行
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_concurrent_nodes) as executor:
            # 提交所有节点任务
            future_to_node = {}
            for node_name in stage_nodes:
                plugin = self.plugins.get(node_name)
                if not plugin:
                    raise ValueError(f"Plugin {node_name} not found")

                future = executor.submit(self.run_node, plugin, context)
                future_to_node[future] = (node_name, plugin)

            # 收集结果
            for future in concurrent.futures.as_completed(future_to_node):
                node_name, plugin = future_to_node[future]
                try:
                    result = future.result()

                    if result.success:
                        context = plugin.update_context(context, result)
                        context.save_version(self.storage)
                    elif not result.skip and not result.fallback_used:
                        raise RuntimeError(f"Node {node_name} failed: {result.error}")

                except Exception as e:
                    raise RuntimeError(f"Node {node_name} execution error: {str(e)}")

        return context

    def calculate_max_concurrency(self) -> int:
        """
        计算最大并发度（基于GPU容量）
        
        Returns:
            推荐的最大并发节点数
        """
        if self.device_pool:
            return self.device_pool.get_available_concurrency()
        else:
            # 默认并发度
            return self.max_concurrent_nodes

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