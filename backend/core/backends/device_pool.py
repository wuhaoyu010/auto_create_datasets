# backend/core/backends/device_pool.py
import torch
from typing import Dict, Optional

class DevicePool:
    """显存池管理，按需加载 + LRU 淘汰"""

    def __init__(self, gpu_ids: list, max_memory_per_gpu: float = 0.8):
        self.devices = [torch.device(f"cuda:{gpu_id}") for gpu_id in gpu_ids]
        self.max_memory = max_memory_per_gpu
        self.loaded_models: Dict[str, torch.device] = {}
        self.lru_order: list = []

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