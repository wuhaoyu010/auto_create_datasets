# backend/core/backends/device_pool.py
"""
显存池管理，按需加载 + LRU 淘汰 + 资源锁（阶段二扩展）
"""
import torch
from typing import Dict, Optional, List
import threading
import asyncio

class DevicePool:
    """显存池管理，按需加载 + LRU 淘汰"""

    def __init__(self, gpu_ids: list, max_memory_per_gpu: float = 0.8):
        self.devices = [torch.device(f"cuda:{gpu_id}") for gpu_id in gpu_ids]
        self.max_memory = max_memory_per_gpu
        self.loaded_models: Dict[str, torch.device] = {}
        self.lru_order: list = []
        self.resource_locks: Dict[str, Dict[str, str]] = {}  # 资源锁 {task_id: {model: model_name}}
        self._lock = threading.Lock()  # 用于同步锁操作

    def allocate(self, model_name: str, model_size_gb: float) -> torch.device:
        # 1. 如果已加载，直接返回
        if model_name in self.loaded_models:
            self.lru_order.append(model_name)  # 更新 LRU
            return self.loaded_models[model_name]

        # 2. 找有空余显存的设备
        device = self.find_available_device(model_size_gb)
        if device:
            self.loaded_models[model_name] = device
            self.lru_order.append(model_name)
            return device

        # 3. 没有空余，按 LRU 淘汰最久未用的模型
        victim = self.lru_order.pop(0)
        self.unload(victim)
        device = self.find_available_device(model_size_gb)
        self.loaded_models[model_name] = device
        return device

    def unload(self, model_name: str) -> None:
        """卸载模型"""
        if model_name in self.loaded_models:
            # 实际卸载需要在模型类中实现
            del self.loaded_models[model_name]
            if model_name in self.lru_order:
                self.lru_order.remove(model_name)
            # 只在 CUDA 可用时清空缓存
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except (AssertionError, RuntimeError):
                pass

    def find_available_device(self, model_size_gb: float) -> Optional[torch.device]:
        """查找有空余显存的设备"""
        for device in self.devices:
            # 如果是 CPU 设备，直接返回（CPU 不需要显存管理）
            if device.type == "cpu":
                return device

            # CUDA 设备的显存检查
            try:
                total_memory = torch.cuda.get_device_properties(device).total_memory
                reserved_memory = torch.cuda.memory_reserved(device)
                available = (total_memory * self.max_memory - reserved_memory) / (1024**3)
                if available >= model_size_gb:
                    return device
            except (AssertionError, RuntimeError):
                # CUDA 不可用时，假设有足够空间
                return device
        return None

    # ========== 资源锁方法（阶段二扩展）==========

    def add_lock(self, task_id: str, model_name: str) -> None:
        """
        为任务添加资源锁
        
        Args:
            task_id: 任务ID
            model_name: 锁定的模型名称
        """
        with self._lock:
            self.resource_locks[task_id] = {
                "model": model_name,
                "timestamp": torch.tensor(0)  # 使用torch tensor作为时间戳（MVP阶段mock）
            }

    def remove_lock(self, task_id: str) -> None:
        """
        移除任务的资源锁
        
        Args:
            task_id: 任务ID
        """
        with self._lock:
            if task_id in self.resource_locks:
                del self.resource_locks[task_id]

    def is_locked(self, model_name: str, requesting_task_id: str) -> bool:
        """
        检查模型是否被锁定（其他任务占用）
        
        Args:
            model_name: 模型名称
            requesting_task_id: 请求的任务ID
            
        Returns:
            是否被锁定（True表示被其他任务锁定）
        """
        with self._lock:
            for task_id, lock_info in self.resource_locks.items():
                if lock_info["model"] == model_name:
                    # 如果是自己持有的锁，不算锁定
                    if task_id == requesting_task_id:
                        return False
                    # 否则被其他任务锁定
                    return True
            return False

    def clear_locks(self) -> None:
        """清除所有资源锁"""
        with self._lock:
            self.resource_locks.clear()

    def get_locked_models(self) -> List[str]:
        """
        获取当前被锁定的模型列表
        
        Returns:
            锁定的模型名称列表
        """
        with self._lock:
            return [lock_info["model"] for lock_info in self.resource_locks.values()]

    def get_available_concurrency(self) -> int:
        """
        根据GPU容量计算可用并发度
        
        Returns:
            推荐的最大并发节点数
        """
        # MVP阶段简单实现：基于GPU数量计算
        # 每个GPU可以加载2-3个大模型
        try:
            if torch.cuda.is_available():
                num_gpus = torch.cuda.device_count()
                # 假设每个GPU最多并发执行3个模型推理
                return num_gpus * 3
            else:
                # CPU模式，默认并发度为2
                return 2
        except (AssertionError, RuntimeError):
            return 2