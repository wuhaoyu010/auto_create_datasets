# backend/tests/test_orchestrator/test_parallel.py
"""
并行编排和资源锁测试
测试并行DAG执行、并发度配置、GPU资源锁等功能
"""
import pytest
import asyncio
import time
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from core.orchestrator.orchestrator import Orchestrator
from core.backends.device_pool import DevicePool
from core.plugins.base import PluginBase, PluginResult
from core.orchestrator.context import Context
from core.utils.storage import MinIOStorage


class TestDevicePoolLock:
    """DevicePool资源锁测试"""

    def test_add_lock(self):
        """测试添加资源锁"""
        pool = DevicePool([0], max_memory_per_gpu=0.8)
        pool.add_lock("task-1", "sam2")

        assert "task-1" in pool.resource_locks
        assert pool.resource_locks["task-1"]["model"] == "sam2"

    def test_remove_lock(self):
        """测试移除资源锁"""
        pool = DevicePool([0], max_memory_per_gpu=0.8)
        pool.add_lock("task-1", "sam2")
        pool.remove_lock("task-1")

        assert "task-1" not in pool.resource_locks

    def test_lock_prevents_allocation(self):
        """测试锁防止分配"""
        pool = DevicePool([0], max_memory_per_gpu=0.8)
        pool.add_lock("task-1", "sam2")

        # 尝试分配同一个模型，应该等待锁释放
        # 这里测试锁的逻辑，实际实现会使用asyncio锁
        assert pool.is_locked("sam2", "task-1") is False  # 自己的锁可以访问
        assert pool.is_locked("sam2", "task-2") is True   # 其他任务的锁不能访问

    def test_multiple_locks(self):
        """测试多个资源锁"""
        pool = DevicePool([0], max_memory_per_gpu=0.8)
        pool.add_lock("task-1", "sam2")
        pool.add_lock("task-2", "anydoor")

        assert pool.is_locked("sam2", "task-1") is False
        assert pool.is_locked("anydoor", "task-2") is False
        assert pool.is_locked("sam2", "task-2") is True
        assert pool.is_locked("anydoor", "task-1") is True

    def test_clear_all_locks(self):
        """测试清除所有锁"""
        pool = DevicePool([0], max_memory_per_gpu=0.8)
        pool.add_lock("task-1", "sam2")
        pool.add_lock("task-2", "anydoor")

        pool.clear_locks()
        assert len(pool.resource_locks) == 0


class TestOrchestratorParallel:
    """并行编排测试"""

    @pytest.fixture
    def mock_backend(self):
        """模拟后端"""
        backend = Mock()
        backend.segment = Mock(return_value=np.zeros((100, 100)))
        backend.insert = Mock(return_value=(np.zeros((100, 100, 3)), np.zeros((100, 100))))
        backend.inpaint = Mock(return_value=np.zeros((100, 100, 3)))
        backend.repair = Mock(return_value=np.zeros((100, 100, 3)))
        backend.review = Mock(return_value={"score": 0.85, "issues": []})
        backend.label = Mock(return_value=("yolo", "coco"))
        return backend

    @pytest.fixture
    def mock_storage(self):
        """模拟存储"""
        storage = Mock(spec=MinIOStorage)
        storage.upload_file = Mock(return_value="http://minio/test")
        storage.download_file = Mock(return_value="/tmp/test")
        return storage

    @pytest.fixture
    def mock_plugins(self):
        """模拟插件"""
        class MockPlugin(PluginBase):
            def __init__(self, name, execution_time=0.1):
                super().__init__()
                self.plugin_name = name
                self.execution_time = execution_time

            def validate_input(self, context):
                from core.plugins.base import ValidationResult
                return ValidationResult(valid=True, missing_fields=[])

            def execute(self, context, backend):
                time.sleep(self.execution_time)  # 模拟执行时间
                return PluginResult(success=True, data={})

            def update_context(self, context, result):
                return context

            def supports_fallback(self):
                return False

        return [
            MockPlugin("plugin-a", execution_time=0.5),
            MockPlugin("plugin-b", execution_time=0.5),
            MockPlugin("plugin-c", execution_time=0.5)
        ]

    def test_parallel_dag_execution(self, mock_backend, mock_storage, mock_plugins):
        """测试并行DAG执行"""
        orchestrator = Orchestrator(mock_backend, mock_storage, max_concurrent_nodes=3)

        # 注册插件
        for plugin in mock_plugins:
            orchestrator.register_plugin(plugin)

        # 加载并行模板（plugin-a, plugin-b, plugin-c可以并行）
        orchestrator.templates["parallel"] = {
            "nodes": ["plugin-a", "plugin-b", "plugin-c"],
            "parallel_groups": [["plugin-a", "plugin-b", "plugin-c"]]  # 定义并行组
        }

        context = Context(task_id="test-task-1", template="parallel")
        start_time = time.time()

        result_context = orchestrator.run_task_parallel(context, "parallel")

        elapsed_time = time.time() - start_time

        # 并行执行应该在约0.5秒完成（而非顺序的1.5秒）
        assert elapsed_time < 1.0  # 并行执行比顺序快

    def test_max_concurrent_nodes_limit(self, mock_backend, mock_storage, mock_plugins):
        """测试最大并发节点限制"""
        orchestrator = Orchestrator(mock_backend, mock_storage, max_concurrent_nodes=2)

        # 注册插件
        for plugin in mock_plugins:
            orchestrator.register_plugin(plugin)

        # 加载模板
        orchestrator.templates["limited"] = {
            "nodes": ["plugin-a", "plugin-b", "plugin-c"],
            "parallel_groups": [["plugin-a", "plugin-b", "plugin-c"]]
        }

        context = Context(task_id="test-task-2", template="limited")
        start_time = time.time()

        result_context = orchestrator.run_task_parallel(context, "limited")

        elapsed_time = time.time() - start_time

        # 限制为2并发，应该需要约1.0秒（3个任务，2并发）
        assert elapsed_time >= 1.0

    def test_parallel_with_sequential_dependency(self, mock_backend, mock_storage, mock_plugins):
        """测试并行+顺序依赖混合"""
        class MockPluginD(PluginBase):
            def __init__(self):
                super().__init__()
                self.plugin_name = "plugin-d"
                self.execution_time = 0.1

            def validate_input(self, context):
                from core.plugins.base import ValidationResult
                return ValidationResult(valid=True, missing_fields=[])

            def execute(self, context, backend):
                time.sleep(0.1)
                return PluginResult(success=True, data={})

            def update_context(self, context, result):
                return context

            def supports_fallback(self):
                return False

        plugin_d = MockPluginD()
        mock_plugins.append(plugin_d)

        orchestrator = Orchestrator(mock_backend, mock_storage, max_concurrent_nodes=3)

        for plugin in mock_plugins:
            orchestrator.register_plugin(plugin)

        # 定义DAG：plugin-a,b,c并行，plugin-d依赖他们完成后执行
        orchestrator.templates["mixed"] = {
            "nodes": ["plugin-a", "plugin-b", "plugin-c", "plugin-d"],
            "parallel_groups": [["plugin-a", "plugin-b", "plugin-c"]],
            "dependencies": {
                "plugin-d": ["plugin-a", "plugin-b", "plugin-c"]
            }
        }

        context = Context(task_id="test-task-3", template="mixed")
        result_context = orchestrator.run_task_parallel(context, "mixed")

        # 应该成功执行所有节点
        assert result_context is not None

    def test_gpu_adaptive_concurrency(self, mock_backend, mock_storage):
        """测试GPU容量自适应并发"""
        # 创建GPU池（模拟2个GPU）
        device_pool = DevicePool([0, 1], max_memory_per_gpu=0.8)

        orchestrator = Orchestrator(mock_backend, mock_storage, device_pool=device_pool)
        orchestrator.max_concurrent_nodes = orchestrator.calculate_max_concurrency()

        # 2个GPU，每个最多加载3个大模型，应该有合理的并发度
        assert orchestrator.max_concurrent_nodes >= 2

    def test_sequential_execution_default(self, mock_backend, mock_storage, mock_plugins):
        """测试默认顺序执行（向后兼容）"""
        orchestrator = Orchestrator(mock_backend, mock_storage)

        for plugin in mock_plugins[:3]:
            orchestrator.register_plugin(plugin)

        orchestrator.templates["sequential"] = {
            "nodes": ["plugin-a", "plugin-b", "plugin-c"]
        }

        context = Context(task_id="test-task-4", template="sequential")
        start_time = time.time()

        # 使用原有的run_task方法，应该顺序执行
        result_context = orchestrator.run_task(context, "sequential")

        elapsed_time = time.time() - start_time

        # 顺序执行应该需要约1.5秒
        assert elapsed_time >= 1.5

        # 确保原有方法不受影响（向后兼容）
        assert result_context is not None


class TestOrchestratorPerformance:
    """性能测试（顺序vs并行）"""

    @pytest.fixture
    def performance_plugins(self):
        """性能测试插件"""
        class PerfPlugin(PluginBase):
            def __init__(self, name):
                super().__init__()
                self.plugin_name = name

            def validate_input(self, context):
                from core.plugins.base import ValidationResult
                return ValidationResult(valid=True, missing_fields=[])

            def execute(self, context, backend):
                time.sleep(1.0)  # 模拟1秒执行
                return PluginResult(success=True, data={})

            def update_context(self, context, result):
                return context

            def supports_fallback(self):
                return False

        return [PerfPlugin(f"perf-{i}") for i in range(5)]

    def test_sequential_5_nodes(self, performance_plugins):
        """顺序执行5个节点（基准）"""
        backend = Mock()
        storage = Mock(spec=MinIOStorage)

        orchestrator = Orchestrator(backend, storage)
        for plugin in performance_plugins:
            orchestrator.register_plugin(plugin)

        orchestrator.templates["perf-test"] = {
            "nodes": [p.plugin_name for p in performance_plugins]
        }

        context = Context(task_id="perf-1", template="perf-test")
        start = time.time()

        orchestrator.run_task(context, "perf-test")

        sequential_time = time.time() - start
        print(f"Sequential execution time: {sequential_time:.2f}s")

        # 顺序执行5个1秒任务，应该约5秒
        assert sequential_time >= 5.0

        return sequential_time

    def test_parallel_5_nodes(self, performance_plugins):
        """并行执行5个节点（对比）"""
        backend = Mock()
        storage = Mock(spec=MinIOStorage)

        orchestrator = Orchestrator(backend, storage, max_concurrent_nodes=5)
        for plugin in performance_plugins:
            orchestrator.register_plugin(plugin)

        orchestrator.templates["perf-test-parallel"] = {
            "nodes": [p.plugin_name for p in performance_plugins],
            "parallel_groups": [[p.plugin_name for p in performance_plugins]]
        }

        context = Context(task_id="perf-2", template="perf-test-parallel")
        start = time.time()

        orchestrator.run_task_parallel(context, "perf-test-parallel")

        parallel_time = time.time() - start
        print(f"Parallel execution time: {parallel_time:.2f}s")

        # 并行执行5个任务（最大并发5），应该约1秒
        assert parallel_time < 2.0

        return parallel_time

    def test_speedup_ratio(self, performance_plugins):
        """测试加速比"""
        # 顺序执行
        backend = Mock()
        storage = Mock(spec=MinIOStorage)

        orchestrator_seq = Orchestrator(backend, storage)
        for plugin in performance_plugins:
            orchestrator_seq.register_plugin(plugin)

        orchestrator_seq.templates["seq"] = {
            "nodes": [p.plugin_name for p in performance_plugins]
        }

        context = Context(task_id="perf-3", template="seq")
        start_seq = time.time()
        orchestrator_seq.run_task(context, "seq")
        sequential_time = time.time() - start_seq

        # 并行执行
        orchestrator_par = Orchestrator(backend, storage, max_concurrent_nodes=5)
        for plugin in performance_plugins:
            orchestrator_par.register_plugin(plugin)

        orchestrator_par.templates["par"] = {
            "nodes": [p.plugin_name for p in performance_plugins],
            "parallel_groups": [[p.plugin_name for p in performance_plugins]]
        }

        context = Context(task_id="perf-4", template="par")
        start_par = time.time()
        orchestrator_par.run_task_parallel(context, "par")
        parallel_time = time.time() - start_par

        # 计算加速比
        speedup = sequential_time / parallel_time
        print(f"Speedup ratio: {speedup:.2f}x")

        # 5个任务的加速比应该接近5
        assert speedup >= 3.0  # 至少3倍加速


# 需要导入numpy
import numpy as np


class TestResourceLockIntegration:
    """资源锁集成测试"""

    def test_lock_with_parallel_execution(self):
        """测试锁与并行执行的集成"""
        device_pool = DevicePool([0, 1])

        # 添加任务锁
        device_pool.add_lock("task-1", "sam2")
        device_pool.add_lock("task-2", "anydoor")

        # 验证锁状态
        assert device_pool.is_locked("sam2", "task-1") is False
        assert device_pool.is_locked("anydoor", "task-2") is False
        assert device_pool.is_locked("sam2", "task-3") is True

    def test_lock_cleanup_after_task(self):
        """测试任务完成后锁清理"""
        device_pool = DevicePool([0])

        # 任务开始时添加锁
        device_pool.add_lock("task-1", "sam2")
        assert "task-1" in device_pool.resource_locks

        # 任务完成后移除锁
        device_pool.remove_lock("task-1")
        assert "task-1" not in device_pool.resource_locks