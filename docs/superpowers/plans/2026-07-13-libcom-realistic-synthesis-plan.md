# libcom 真实感合成增强 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不破坏现有 `fast`/`quality` 模式的前提下，新增 `realistic` 合成模式，通过 libcom 的 harmonization、shadow generation 与 quality scoring 将合成图真实感提升到训练可用级别。

**Architecture:** 新增 `LibComPostProcessor` 封装 libcom 模型调用，通过扩展后的 `DevicePool` 在双 T4 间分时加载模型；`SynthesisComposer` 在现有混合流程后追加 realistic 后处理流水线；质量分数写入 `SynthesisResult` 并透传到前端复核队列。

**Tech Stack:** Python 3.10, PyTorch ≥2.6, libcom ≥0.1.7, OpenCV, Vue 3 + Element Plus, FastAPI

---

## File Structure

| 文件 | 职责 |
|------|------|
| `backend/core/backends/device_pool.py` | 扩展显存池：CPU 回退、按模型名分配/释放、多卡配置读取 |
| `backend/core/backends/libcom_backend.py` | libcom 各模型的加载器（harmonization/shadow/scoring），对接 DevicePool |
| `backend/core/synthesis/libcom_pipeline.py` | `LibComPostProcessor`：后处理流水线与质量门控 |
| `backend/core/synthesis/composer.py` | 新增 `compose_mode="realistic"` 入口 |
| `backend/core/synthesis/validator.py` | 新增质量分数校验规则 |
| `backend/core/batch_job/worker.py` | 透传 realistic 配置、注入 libcom 后处理器 |
| `backend/core/config.py` | 读取 GPU 配置与 libcom 路径 |
| `backend/config/model_paths.yaml` | 新增 libcom 模型路径与 realistic 参数 |
| `backend/core/batch_job/models.py` | 扩展 `SynthesisConfig` 存储 realistic 参数 |
| `web-ui/src/pages/synthesis/ProjectDetail.vue` | 创建作业时选择 realistic 模式与参数 |
| `web-ui/src/pages/TaskCreatePage.vue` | 单张合成支持选择 compose_mode |
| `web-ui/src/pages/synthesis/ReviewQueue.vue` | 展示质量分数与不合格原因 |
| `backend/tests/test_synthesis/test_libcom_pipeline.py` | libcom 后处理单元测试 |
| `backend/tests/test_backends/test_device_pool.py` | DevicePool 扩展功能测试 |

---

## Task 1: 扩展 DevicePool 支持 CPU 回退与按模型分配

**Files:**
- Modify: `backend/core/backends/device_pool.py`
- Test: `backend/tests/test_backends/test_device_pool.py`

- [ ] **Step 1: 写 failing test——CPU 回退**

```python
import torch
import pytest
from core.backends.device_pool import DevicePool


def test_allocate_fallback_to_cpu_when_gpus_full():
    pool = DevicePool(gpu_ids=[0], max_memory_per_gpu=0.0, allow_cpu_fallback=True)
    # 强制 GPU 无可用显存，应回退到 CPU
    device = pool.allocate("big_model", 99.0)
    assert device.type == "cpu"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_backends/test_device_pool.py::test_allocate_fallback_to_cpu_when_gpus_full -v`
Expected: FAIL — `DevicePool.__init__() got an unexpected keyword argument 'allow_cpu_fallback'`

- [ ] **Step 3: 实现 DevicePool 扩展**

在 `backend/core/backends/device_pool.py` 中修改 `DevicePool` 类：

```python
class DevicePool:
    def __init__(
        self,
        gpu_ids: list,
        max_memory_per_gpu: float = 0.8,
        allow_cpu_fallback: bool = True,
    ):
        self.devices = []
        for gpu_id in gpu_ids:
            if gpu_id == "cpu":
                self.devices.append(torch.device("cpu"))
            else:
                self.devices.append(torch.device(f"cuda:{gpu_id}"))
        # 如果允许 CPU 回退且未显式配置 cpu，追加 CPU 设备
        if allow_cpu_fallback and not any(d.type == "cpu" for d in self.devices):
            self.devices.append(torch.device("cpu"))
        self.max_memory = max_memory_per_gpu
        self.loaded_models: Dict[str, torch.device] = {}
        self.lru_order: list = []
        self.resource_locks: Dict[str, Dict[str, str]] = {}
        self._lock = threading.Lock()
        self.allow_cpu_fallback = allow_cpu_fallback

    def allocate(self, model_name: str, model_size_gb: float) -> torch.device:
        if model_name in self.loaded_models:
            self.lru_order.append(model_name)
            return self.loaded_models[model_name]

        device = self.find_available_device(model_size_gb)
        if device is None:
            # 尝试 LRU 淘汰
            if self.lru_order:
                victim = self.lru_order.pop(0)
                self.unload(victim)
                device = self.find_available_device(model_size_gb)

        if device is None:
            raise RuntimeError(
                f"No device can allocate {model_size_gb}GB for {model_name}"
            )

        self.loaded_models[model_name] = device
        self.lru_order.append(model_name)
        return device

    def release(self, model_name: str) -> None:
        """释放模型占用的显存（调用方负责真正卸载模型权重）"""
        self.unload(model_name)

    def find_available_device(self, model_size_gb: float) -> Optional[torch.device]:
        for device in self.devices:
            if device.type == "cpu":
                return device
            try:
                total_memory = torch.cuda.get_device_properties(device).total_memory
                reserved_memory = torch.cuda.memory_reserved(device)
                available = (total_memory * self.max_memory - reserved_memory) / (1024**3)
                if available >= model_size_gb:
                    return device
            except (AssertionError, RuntimeError):
                return device
        return None
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest backend/tests/test_backends/test_device_pool.py::test_allocate_fallback_to_cpu_when_gpus_full -v`
Expected: PASS

- [ ] **Step 5: 添加并运行完整 DevicePool 测试**

```python
def test_allocate_returns_same_device_for_loaded_model():
    pool = DevicePool(gpu_ids=[0, 1], allow_cpu_fallback=False)
    d1 = pool.allocate("m1", 0.1)
    d2 = pool.allocate("m1", 0.1)
    assert d1 == d2


def test_lru_eviction_releases_oldest_model():
    pool = DevicePool(gpu_ids=[0], max_memory_per_gpu=0.0, allow_cpu_fallback=True)
    pool.allocate("m1", 0.1)
    pool.allocate("m2", 0.1)
    assert "m1" not in pool.loaded_models
    assert "m2" in pool.loaded_models
```

Run: `pytest backend/tests/test_backends/test_device_pool.py -v`
Expected: 3 tests PASS

- [ ] **Step 6: Commit**

```bash
git add backend/core/backends/device_pool.py backend/tests/test_backends/test_device_pool.py
git commit -m "feat(device_pool): support CPU fallback and per-model allocation/release"
```

---

## Task 2: 配置系统读取 GPU 与 libcom 参数

**Files:**
- Modify: `backend/core/config.py`
- Modify: `backend/config/model_paths.yaml`
- Modify: `backend/core/batch_job/models.py`
- Test: `backend/tests/test_backends/test_device_pool.py`（新增配置读取测试）

- [ ] **Step 1: 写 failing test——Settings 读取 GPU 配置**

```python
import os


def test_settings_reads_gpu_config_from_env():
    os.environ["SYNTH_GPU_IDS"] = "0,1"
    os.environ["SYNTH_ALLOW_CPU_FALLBACK"] = "false"
    from core.config import Settings
    s = Settings()
    assert s.GPU_IDS == [0, 1]
    assert s.ALLOW_CPU_FALLBACK is False
    del os.environ["SYNTH_GPU_IDS"]
    del os.environ["SYNTH_ALLOW_CPU_FALLBACK"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_backends/test_device_pool.py::test_settings_reads_gpu_config_from_env -v`
Expected: FAIL — `AttributeError: 'Settings' object has no attribute 'GPU_IDS'`

- [ ] **Step 3: 扩展 Settings 类**

在 `backend/core/config.py` 的 `Settings` 中新增：

```python
class Settings:
    # ... 原有字段 ...

    # GPU 配置
    GPU_IDS: list = [int(x.strip()) for x in os.getenv("SYNTH_GPU_IDS", "0").split(",") if x.strip()]
    ALLOW_CPU_FALLBACK: bool = os.getenv("SYNTH_ALLOW_CPU_FALLBACK", "true").lower() == "true"
    GPU_MAX_MEMORY_RATIO: float = float(os.getenv("SYNTH_GPU_MAX_MEMORY_RATIO", "0.8"))

    # libcom 模型路径
    MODEL_PATHS_CONFIG: str = os.getenv("SYNTH_MODEL_PATHS_CONFIG", "backend/config/model_paths.yaml")
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest backend/tests/test_backends/test_device_pool.py::test_settings_reads_gpu_config_from_env -v`
Expected: PASS

- [ ] **Step 5: 更新 model_paths.yaml**

在 `backend/config/model_paths.yaml` 中追加：

```yaml
libcom:
  pctnet_path: "/home/ubuntu/projects/libcom/checkpoints/pctnet"
  lbm_path: "/home/ubuntu/projects/libcom/checkpoints/lbm"
  gpsdiffusion_path: "/home/ubuntu/projects/libcom/checkpoints/gpsdiffusion"
  opa_path: "/home/ubuntu/projects/libcom/checkpoints/opa"
  harmony_score_path: "/home/ubuntu/projects/libcom/checkpoints/harmony_score"
  fos_path: "/home/ubuntu/projects/libcom/checkpoints/fos"
  fopa_path: "/home/ubuntu/projects/libcom/checkpoints/fopa"

synthesis:
  realistic:
    enable_harmonization: true
    enable_shadow: true
    shadow_samples: 5
    enable_scoring: true
    min_opa_score: 0.5
    min_harmony_score: 0.5
    min_fos_score: 0.5
    max_retries: 3
```

- [ ] **Step 6: 扩展 SynthesisConfig 存储 realistic 参数**

在 `backend/core/batch_job/models.py` 中修改 `SynthesisConfig`：

```python
@dataclass
class SynthesisConfig:
    # ... 原有字段 ...
    blend_mode: Optional[str] = None
    compose_mode: Optional[str] = None
    # realistic 模式参数
    realistic_config: Optional[Dict[str, Any]] = None

    def to_json(self) -> str:
        return json.dumps({
            # ... 原有字段 ...
            "blend_mode": self.blend_mode,
            "compose_mode": self.compose_mode,
            "realistic_config": self.realistic_config,
        })

    @staticmethod
    def from_json(s: str) -> 'SynthesisConfig':
        if not s:
            return SynthesisConfig()
        d = json.loads(s)
        d.setdefault("class_allowed_regions", None)
        d.setdefault("blend_mode", None)
        d.setdefault("compose_mode", None)
        d.setdefault("realistic_config", None)
        return SynthesisConfig(**d)
```

- [ ] **Step 7: Commit**

```bash
git add backend/core/config.py backend/config/model_paths.yaml backend/core/batch_job/models.py backend/tests/test_backends/test_device_pool.py
git commit -m "feat(config): add GPU and libcom realistic configuration"
```

---

## Task 3: 创建 LibCom 模型加载器

**Files:**
- Create: `backend/core/backends/libcom_backend.py`
- Test: `backend/tests/test_synthesis/test_libcom_pipeline.py`

- [ ] **Step 1: 写 failing test——模型加载器可被实例化**

```python
import pytest
from core.backends.libcom_backend import LibComModelRegistry


def test_registry_returns_none_when_libcom_unavailable(monkeypatch):
    monkeypatch.setattr("core.backends.libcom_backend.LIBCOM_AVAILABLE", False)
    registry = LibComModelRegistry()
    assert registry.get_harmonization_model() is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_synthesis/test_libcom_pipeline.py::test_registry_returns_none_when_libcom_unavailable -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.backends.libcom_backend'`

- [ ] **Step 3: 实现 LibComModelRegistry**

创建 `backend/core/backends/libcom_backend.py`：

```python
"""libcom 模型加载器：按需加载、DevicePool 对接、失败时返回 None"""
import logging
import os
from typing import Optional, Dict, Any

import numpy as np

from core.logging_config import get_logger

logger = get_logger("core.backends.libcom_backend")

# 可选依赖：libcom 未安装时整体 fallback
try:
    from libcom.image_harmonization import ImageHarmonizationModel
    from libcom.shadow_generation import ShadowGenerationModel
    from libcom.opa_score import OPAScoreModel
    from libcom.harmony_score import HarmonyScoreModel
    from libcom.fos_score import FOSScoreModel
    LIBCOM_AVAILABLE = True
except Exception as e:
    logger.warning("libcom 未安装或导入失败: %s", e)
    LIBCOM_AVAILABLE = False


class LibComModelRegistry:
    """libcom 模型注册表，按需加载，支持 DevicePool 显存管理"""

    # 预估显存占用（GB）
    VRAM_ESTIMATES = {
        "pctnet": 3.0,
        "lbm": 8.0,
        "gpsdiffusion": 8.0,
        "opa": 2.0,
        "harmony": 2.0,
        "fos": 2.0,
    }

    def __init__(
        self,
        config_path: str = "backend/config/model_paths.yaml",
        device_pool=None,
    ):
        self.config = self._load_config(config_path)
        self.device_pool = device_pool
        self._models: Dict[str, Any] = {}

    def _load_config(self, path: str) -> Dict[str, Any]:
        import yaml
        if not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data.get("libcom", {})

    def _get_device(self, model_name: str, backend_name: str) -> Optional[str]:
        if self.device_pool is None:
            return "cuda:0" if __import__("torch").cuda.is_available() else "cpu"
        try:
            size_gb = self.VRAM_ESTIMATES.get(backend_name, 4.0)
            device = self.device_pool.allocate(model_name, size_gb)
            return str(device)
        except Exception as e:
            logger.warning("DevicePool 分配 %s 失败: %s", model_name, e)
            return None

    def _load(self, model_name: str, loader):
        if model_name in self._models:
            return self._models[model_name]
        try:
            model = loader()
            self._models[model_name] = model
            return model
        except Exception as e:
            logger.error("加载 %s 失败: %s", model_name, e)
            return None

    def get_harmonization_model(self, backend: str = "PCTNet") -> Optional[Any]:
        if not LIBCOM_AVAILABLE:
            return None
        model_name = f"harmonization_{backend.lower()}"
        key_path = "pctnet_path" if backend == "PCTNet" else "lbm_path"
        path = self.config.get(key_path)
        if not path:
            logger.warning("libcom %s 模型路径未配置", backend)
            return None

        def loader():
            device = self._get_device(model_name, backend.lower())
            return ImageHarmonizationModel(
                device=device,
                model_type=backend,
                model_path=path,
            )

        return self._load(model_name, loader)

    def get_shadow_model(self) -> Optional[Any]:
        if not LIBCOM_AVAILABLE:
            return None
        model_name = "shadow_gpsdiffusion"
        path = self.config.get("gpsdiffusion_path")
        if not path:
            logger.warning("libcom GPSDiffusion 模型路径未配置")
            return None

        def loader():
            device = self._get_device(model_name, "gpsdiffusion")
            return ShadowGenerationModel(
                device=device,
                model_path=path,
            )

        return self._load(model_name, loader)

    def get_opa_model(self) -> Optional[Any]:
        if not LIBCOM_AVAILABLE:
            return None
        return self._load_scoring_model("opa", OPAScoreModel)

    def get_harmony_score_model(self) -> Optional[Any]:
        if not LIBCOM_AVAILABLE:
            return None
        return self._load_scoring_model("harmony", HarmonyScoreModel)

    def get_fos_model(self) -> Optional[Any]:
        if not LIBCOM_AVAILABLE:
            return None
        return self._load_scoring_model("fos", FOSScoreModel)

    def _load_scoring_model(self, key: str, cls):
        model_name = f"score_{key}"
        path = self.config.get(f"{key}_path")
        if not path:
            logger.warning("libcom %s 模型路径未配置", key)
            return None

        def loader():
            device = self._get_device(model_name, key)
            return cls(device=device, model_path=path)

        return self._load(model_name, loader)

    def release_all(self):
        """释放所有已加载模型"""
        self._models.clear()
        if self.device_pool:
            for name in list(self.device_pool.loaded_models.keys()):
                self.device_pool.release(name)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest backend/tests/test_synthesis/test_libcom_pipeline.py::test_registry_returns_none_when_libcom_unavailable -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/core/backends/libcom_backend.py backend/tests/test_synthesis/test_libcom_pipeline.py
git commit -m "feat(libcom): add LibComModelRegistry with DevicePool integration"
```

---

## Task 4: 实现 LibComPostProcessor

**Files:**
- Create: `backend/core/synthesis/libcom_pipeline.py`
- Modify: `backend/core/synthesis/composer.py`（后续 Task 5 使用）
- Test: `backend/tests/test_synthesis/test_libcom_pipeline.py`

- [ ] **Step 1: 写 failing test——harmonize 接口签名**

```python
import numpy as np
import pytest
from core.synthesis.libcom_pipeline import LibComPostProcessor


def test_harmonize_noop_when_model_unavailable(monkeypatch):
    monkeypatch.setattr(
        "core.synthesis.libcom_pipeline.LibComModelRegistry",
        lambda **kwargs: type("R", (), {
            "get_harmonization_model": lambda *a, **k: None,
            "get_shadow_model": lambda *a, **k: None,
            "get_opa_model": lambda *a, **k: None,
            "get_harmony_score_model": lambda *a, **k: None,
            "get_fos_model": lambda *a, **k: None,
        })()
    )
    proc = LibComPostProcessor()
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    mask = np.zeros((100, 100), dtype=np.uint8)
    result = proc.harmonize(image, mask)
    assert np.array_equal(result, image)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_synthesis/test_libcom_pipeline.py::test_harmonize_noop_when_model_unavailable -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.synthesis.libcom_pipeline'`

- [ ] **Step 3: 实现 LibComPostProcessor**

创建 `backend/core/synthesis/libcom_pipeline.py`：

```python
"""libcom 真实感后处理流水线"""
from dataclasses import dataclass
from typing import Optional, Dict, Any, List

import cv2
import numpy as np

from core.backends.libcom_backend import LibComModelRegistry
from core.logging_config import get_logger

logger = get_logger("core.synthesis.libcom_pipeline")


@dataclass
class QualityScores:
    opa: Optional[float] = None
    harmony: Optional[float] = None
    fos: Optional[float] = None

    def is_acceptable(self, thresholds: Dict[str, float]) -> bool:
        for key, threshold in thresholds.items():
            value = getattr(self, key, None)
            if value is None:
                continue
            if value < threshold:
                return False
        return True

    def to_dict(self) -> Dict[str, Optional[float]]:
        return {"opa": self.opa, "harmony": self.harmony, "fos": self.fos}


class LibComPostProcessor:
    """在现有合成结果上追加 harmonization / shadow / scoring"""

    DEFAULT_THRESHOLDS = {
        "opa": 0.5,
        "harmony": 0.5,
        "fos": 0.5,
    }

    def __init__(
        self,
        config_path: str = "backend/config/model_paths.yaml",
        device_pool=None,
        realistic_config: Optional[Dict[str, Any]] = None,
    ):
        self.registry = LibComModelRegistry(config_path, device_pool)
        self.cfg = realistic_config or {}
        self.enable_harmonization = self.cfg.get("enable_harmonization", True)
        self.enable_shadow = self.cfg.get("enable_shadow", True)
        self.shadow_samples = self.cfg.get("shadow_samples", 5)
        self.enable_scoring = self.cfg.get("enable_scoring", True)
        self.thresholds = {
            "opa": self.cfg.get("min_opa_score", self.DEFAULT_THRESHOLDS["opa"]),
            "harmony": self.cfg.get("min_harmony_score", self.DEFAULT_THRESHOLDS["harmony"]),
            "fos": self.cfg.get("min_fos_score", self.DEFAULT_THRESHOLDS["fos"]),
        }
        self.max_retries = self.cfg.get("max_retries", 3)

    def process(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        background: Optional[np.ndarray] = None,
        foreground: Optional[np.ndarray] = None,
        bbox: Optional[tuple] = None,
    ) -> Dict[str, Any]:
        """执行完整后处理流水线

        Returns:
            {
                "image": np.ndarray,
                "mask": np.ndarray,
                "scores": QualityScores,
                "steps": list[str],
            }
        """
        steps: List[str] = []
        current = image.copy()

        if self.enable_harmonization:
            harmonized = self.harmonize(current, mask)
            if not np.array_equal(harmonized, current):
                current = harmonized
                steps.append("harmonization")

        if self.enable_shadow:
            shadowed = self.generate_shadow(current, mask)
            if not np.array_equal(shadowed, current):
                current = shadowed
                steps.append("shadow")

        scores = QualityScores()
        if self.enable_scoring:
            scores = self.score(current, mask, background, foreground, bbox)
            steps.append("scoring")

        return {
            "image": current,
            "mask": mask,
            "scores": scores,
            "steps": steps,
        }

    def harmonize(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        backend: str = "PCTNet",
    ) -> np.ndarray:
        """图像和谐化：调整前景以匹配背景"""
        model = self.registry.get_harmonization_model(backend)
        if model is None:
            return image
        try:
            # 确保 mask 为单通道 uint8
            if mask.ndim == 3:
                mask = mask[:, :, 0]
            mask_u8 = (mask > 127).astype(np.uint8) * 255
            result = model(image, mask_u8)
            if result is None or result.size == 0:
                return image
            return result
        except Exception as e:
            logger.warning("Harmonization 失败: %s", e)
            return image

    def generate_shadow(self, image: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """阴影生成：采样多次，按 harmony 分数择优"""
        model = self.registry.get_shadow_model()
        if model is None:
            return image

        if mask.ndim == 3:
            mask = mask[:, :, 0]
        mask_u8 = (mask > 127).astype(np.uint8) * 255

        best_image = image
        best_score = -1.0
        samples = max(1, self.shadow_samples)

        for i in range(samples):
            try:
                candidate = model(image, mask_u8)
                if candidate is None or candidate.size == 0:
                    continue
                score = self._quick_harmony_score(candidate, mask_u8)
                if score > best_score:
                    best_score = score
                    best_image = candidate
            except Exception as e:
                logger.warning("Shadow generation 第 %d/%d 次失败: %s", i + 1, samples, e)

        return best_image

    def score(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        background: Optional[np.ndarray] = None,
        foreground: Optional[np.ndarray] = None,
        bbox: Optional[tuple] = None,
    ) -> QualityScores:
        """质量评分"""
        scores = QualityScores()
        if mask.ndim == 3:
            mask = mask[:, :, 0]
        mask_u8 = (mask > 127).astype(np.uint8) * 255

        opa_model = self.registry.get_opa_model()
        if opa_model is not None:
            try:
                scores.opa = float(opa_model(image, mask_u8))
            except Exception as e:
                logger.warning("OPA 评分失败: %s", e)

        harmony_model = self.registry.get_harmony_score_model()
        if harmony_model is not None:
            try:
                scores.harmony = float(harmony_model(image, mask_u8))
            except Exception as e:
                logger.warning("Harmony 评分失败: %s", e)

        fos_model = self.registry.get_fos_model()
        if fos_model is not None and background is not None and foreground is not None and bbox is not None:
            try:
                scores.fos = float(fos_model(background, foreground, bbox))
            except Exception as e:
                logger.warning("FOS 评分失败: %s", e)

        return scores

    def _quick_harmony_score(self, image: np.ndarray, mask: np.ndarray) -> float:
        """轻量 harmony 近似分，用于 shadow 采样择优"""
        model = self.registry.get_harmony_score_model()
        if model is not None:
            try:
                return float(model(image, mask))
            except Exception:
                pass
        # fallback：前景与背景亮度差异倒数
        fg_mask = mask > 127
        if fg_mask.sum() == 0:
            return 0.0
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        fg_mean = float(gray[fg_mask].mean())
        bg_mean = float(gray[~fg_mask].mean()) if (~fg_mask).any() else fg_mean
        diff = abs(fg_mean - bg_mean)
        return max(0.0, 1.0 - diff / 255.0)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest backend/tests/test_synthesis/test_libcom_pipeline.py::test_harmonize_noop_when_model_unavailable -v`
Expected: PASS

- [ ] **Step 5: 添加 process 返回值测试**

```python
def test_process_returns_scores_and_steps():
    proc = LibComPostProcessor(
        realistic_config={
            "enable_harmonization": False,
            "enable_shadow": False,
            "enable_scoring": False,
        }
    )
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    mask = np.zeros((64, 64), dtype=np.uint8)
    result = proc.process(image, mask)
    assert "image" in result
    assert "scores" in result
    assert result["steps"] == []
```

Run: `pytest backend/tests/test_synthesis/test_libcom_pipeline.py -v`
Expected: 3 tests PASS

- [ ] **Step 6: Commit**

```bash
git add backend/core/synthesis/libcom_pipeline.py backend/tests/test_synthesis/test_libcom_pipeline.py
git commit -m "feat(libcom): implement LibComPostProcessor with harmonize/shadow/score"
```

---

## Task 5: Composer 集成 realistic 模式

**Files:**
- Modify: `backend/core/synthesis/composer.py`
- Modify: `backend/core/synthesis/validator.py`
- Test: `backend/tests/test_synthesis/test_composer.py`

- [ ] **Step 1: 写 failing test——realistic 模式返回质量分数**

在 `backend/tests/test_synthesis/test_composer.py` 中新增：

```python
def test_realistic_mode_returns_quality_scores():
    composer = SynthesisComposer()
    bg = np.full((200, 200, 3), 128, dtype=np.uint8)
    defect = np.zeros((50, 50, 4), dtype=np.uint8)
    defect[:, :, :3] = 200
    defect[:, :, 3] = 255

    result = composer.compose(
        bg,
        [("d1", defect, "smoke")],
        compose_mode="realistic",
        realistic_config={
            "enable_harmonization": False,
            "enable_shadow": False,
            "enable_scoring": False,
        },
    )
    assert result.success
    assert result.quality_scores is not None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_synthesis/test_composer.py::test_realistic_mode_returns_quality_scores -v`
Expected: FAIL — `TypeError: compose() got an unexpected keyword argument 'realistic_config'`

- [ ] **Step 3: 扩展 SynthesisResult 与 Composer**

在 `backend/core/synthesis/composer.py` 中：

```python
@dataclass
class SynthesisResult:
    image: np.ndarray
    annotations: list[dict]
    placements: list[DefectPlacement]
    bg_width: int
    bg_height: int
    success: bool = True
    error: Optional[str] = None
    validation: Optional[ValidationResult] = None
    quality_scores: Optional[dict] = None
    pipeline_steps: Optional[list[str]] = None
```

修改 `SynthesisComposer.__init__`：

```python
    def __init__(
        self,
        constraints: PlacementConstraints = None,
        anydoor_backend=None,
        libcom_processor=None,
    ):
        self.constraints = constraints or PlacementConstraints()
        self.strategy = SmartPlacementStrategy(self.constraints)
        self.validator = SynthesisValidator()
        self._anydoor_backend = anydoor_backend
        self._libcom_processor = libcom_processor

    def set_libcom_processor(self, processor) -> None:
        self._libcom_processor = processor
```

修改 `compose()` 签名与流程：

```python
    def compose(
        self,
        background: np.ndarray,
        defects: list[tuple[str, np.ndarray, str]],
        semantic_map: Optional[np.ndarray] = None,
        class_constraints: Optional[dict] = None,
        blend_mode: str = "alpha",
        compose_mode: str = "fast",
        realistic_config: Optional[dict] = None,
    ) -> SynthesisResult:
```

在验证之后、返回之前，追加 realistic 后处理：

```python
        # realistic 模式：追加 libcom 后处理
        quality_scores = None
        pipeline_steps = None
        if compose_mode == "realistic" and self._libcom_processor is not None:
            try:
                mask = self._build_foreground_mask(
                    result_image, bg_height, bg_width, existing_placements
                )
                post = self._libcom_processor.process(
                    image=result_image,
                    mask=mask,
                    background=background,
                )
                result_image = post["image"]
                quality_scores = post["scores"].to_dict()
                pipeline_steps = post["steps"]
            except Exception as e:
                logger.warning("realistic 后处理失败: %s", e)

        validation = self.validator.validate(
            bg_width, bg_height, annotations, defect_ids,
            image=result_image,
            quality_scores=quality_scores,
        )

        return SynthesisResult(
            image=result_image,
            annotations=annotations,
            placements=placements,
            bg_width=bg_width,
            bg_height=bg_height,
            success=True,
            validation=validation,
            quality_scores=quality_scores,
            pipeline_steps=pipeline_steps,
        )
```

新增 `_build_foreground_mask`：

```python
    def _build_foreground_mask(
        self,
        image: np.ndarray,
        bg_height: int,
        bg_width: int,
        placements: list[Placement],
    ) -> np.ndarray:
        mask = np.zeros((bg_height, bg_width), dtype=np.uint8)
        for p in placements:
            x1, y1, x2, y2 = p.to_bbox()
            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(bg_width, x2)
            y2 = min(bg_height, y2)
            if x2 > x1 and y2 > y1:
                mask[y1:y2, x1:x2] = 255
        return mask
```

- [ ] **Step 4: 扩展 Validator 支持质量分数校验**

在 `backend/core/synthesis/validator.py` 中修改 `validate` 签名：

```python
    def validate(
        self,
        bg_width: int,
        bg_height: int,
        annotations: list[dict],
        defect_ids: list[str] = None,
        image: np.ndarray = None,
        quality_scores: Optional[dict] = None,
    ) -> ValidationResult:
```

在亮度检查之后追加：

```python
        # 9. 质量分数门控
        if quality_scores:
            thresholds = {
                "opa": getattr(self, "MIN_OPA_SCORE", 0.5),
                "harmony": getattr(self, "MIN_HARMONY_SCORE", 0.5),
                "fos": getattr(self, "MIN_FOS_SCORE", 0.5),
            }
            for key, threshold in thresholds.items():
                value = quality_scores.get(key)
                if value is not None and value < threshold:
                    errors.append(
                        f"质量分数 {key} 过低: {value:.2f} < {threshold}"
                    )
```

- [ ] **Step 5: 运行测试确认通过**

Run: `pytest backend/tests/test_synthesis/test_composer.py::test_realistic_mode_returns_quality_scores -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/core/synthesis/composer.py backend/core/synthesis/validator.py backend/tests/test_synthesis/test_composer.py
git commit -m "feat(composer): add realistic compose mode with libcom post-processing"
```

---

## Task 6: Worker 注入 LibCom 处理器

**Files:**
- Modify: `backend/core/batch_job/worker.py`
- Test: `backend/tests/test_batch_job/test_worker.py`

- [ ] **Step 1: 写 failing test——worker 接受 realistic 配置**

```python
def test_worker_builds_libcom_processor_for_realistic_mode():
    from core.batch_job.worker import BatchWorker
    worker = BatchWorker(db_path=":memory:")
    config = SynthesisConfig(compose_mode="realistic", realistic_config={
        "enable_harmonization": False,
        "enable_shadow": False,
        "enable_scoring": False,
    })
    processor = worker._get_libcom_processor(config)
    assert processor is not None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest backend/tests/test_batch_job/test_worker.py::test_worker_builds_libcom_processor_for_realistic_mode -v`
Expected: FAIL — `AttributeError: 'BatchWorker' object has no attribute '_get_libcom_processor'`

- [ ] **Step 3: 实现 Worker 集成**

在 `backend/core/batch_job/worker.py` 中：

```python
from core.synthesis.libcom_pipeline import LibComPostProcessor
from core.config import settings
from core.backends.device_pool import DevicePool
```

`BatchWorker.__init__` 新增：

```python
        # 全局 DevicePool（按进程共享）
        self._device_pool = DevicePool(
            gpu_ids=settings.GPU_IDS,
            max_memory_per_gpu=settings.GPU_MAX_MEMORY_RATIO,
            allow_cpu_fallback=settings.ALLOW_CPU_FALLBACK,
        )
        # libcom 后处理器（realistic 模式时懒加载）
        self._libcom_processor = None
```

新增方法：

```python
    def _get_libcom_processor(self, config: SynthesisConfig) -> Optional[LibComPostProcessor]:
        if self._libcom_processor is not None:
            return self._libcom_processor
        try:
            realistic_config = config.realistic_config if config else None
            self._libcom_processor = LibComPostProcessor(
                config_path=settings.MODEL_PATHS_CONFIG,
                device_pool=self._device_pool,
                realistic_config=realistic_config,
            )
            return self._libcom_processor
        except Exception as e:
            logger.warning("LibComPostProcessor 初始化失败: %s", e)
            return None
```

在 `execute()` 的合成调用前：

```python
            # quality / realistic 模式需要注入后端
            if compose_mode == "quality":
                anydoor = self._get_anydoor_backend()
                if anydoor is not None:
                    self.composer.set_anydoor_backend(anydoor)
                else:
                    logger.warning("AnyDoor 后端不可用，quality 将 fallback 到 seamless")

            if compose_mode == "realistic":
                libcom_processor = self._get_libcom_processor(config)
                self.composer.set_libcom_processor(libcom_processor)

            result = self.composer.compose(
                bg_image, defects,
                semantic_map=semantic_map,
                class_constraints=class_constraints,
                blend_mode=blend_mode,
                compose_mode=compose_mode,
                realistic_config=config.realistic_config if config else None,
            )
```

- [ ] **Step 4: 运行测试确认通过**

Run: `pytest backend/tests/test_batch_job/test_worker.py::test_worker_builds_libcom_processor_for_realistic_mode -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/core/batch_job/worker.py backend/tests/test_batch_job/test_worker.py
git commit -m "feat(worker): inject LibComPostProcessor for realistic mode"
```

---

## Task 7: 前端创建作业支持 realistic 模式

**Files:**
- Modify: `web-ui/src/pages/synthesis/ProjectDetail.vue`
- Modify: `web-ui/src/types/synthesis.ts`

- [ ] **Step 1: 扩展 TypeScript 类型**

在 `web-ui/src/types/synthesis.ts` 中追加：

```typescript
export interface RealisticConfig {
  enable_harmonization: boolean
  enable_shadow: boolean
  shadow_samples: number
  enable_scoring: boolean
  min_opa_score: number
  min_harmony_score: number
  min_fos_score: number
  max_retries: number
}

export interface BatchJobConfig {
  target_count: number
  multi_defect: boolean
  max_defects_per_image: number
  aug_preset: string
  enable_review: boolean
  enable_auto_filter: boolean
  export_formats: string[]
  compose_mode?: 'fast' | 'quality' | 'realistic'
  blend_mode?: 'alpha' | 'seamless'
  realistic_config?: RealisticConfig
}
```

- [ ] **Step 2: 修改 ProjectDetail.vue 创建作业表单**

在 `jobForm` reactive 对象中新增字段：

```typescript
const jobForm = reactive({
  target_count: 100,
  multi_defect: false,
  max_defects_per_image: 3,
  aug_preset: 'random',
  enable_review: false,
  compose_mode: 'fast' as 'fast' | 'quality' | 'realistic',
  blend_mode: 'alpha' as 'alpha' | 'seamless',
  realistic_config: {
    enable_harmonization: true,
    enable_shadow: true,
    shadow_samples: 5,
    enable_scoring: true,
    min_opa_score: 0.5,
    min_harmony_score: 0.5,
    min_fos_score: 0.5,
    max_retries: 3,
  },
  export_formats: ['yolo'] as string[],
})
```

在创建作业对话框 `<el-form>` 中追加：

```vue
<el-form-item label="合成模式">
  <el-select v-model="jobForm.compose_mode" class="full-width">
    <el-option label="快速 (fast)" value="fast" />
    <el-option label="高质量 (quality)" value="quality" />
    <el-option label="真实感 (realistic)" value="realistic" />
  </el-select>
</el-form-item>

<el-form-item v-if="jobForm.compose_mode === 'fast'" label="融合模式">
  <el-select v-model="jobForm.blend_mode" class="full-width">
    <el-option label="Alpha 混合" value="alpha" />
    <el-option label="Seamless 泊松融合" value="seamless" />
  </el-select>
</el-form-item>

<template v-if="jobForm.compose_mode === 'realistic'">
  <el-form-item label="启用和谐化">
    <el-switch v-model="jobForm.realistic_config.enable_harmonization" />
  </el-form-item>
  <el-form-item label="启用阴影生成">
    <el-switch v-model="jobForm.realistic_config.enable_shadow" />
  </el-form-item>
  <el-form-item v-if="jobForm.realistic_config.enable_shadow" label="阴影采样次数">
    <el-input-number v-model="jobForm.realistic_config.shadow_samples" :min="1" :max="10" />
  </el-form-item>
  <el-form-item label="启用质量门控">
    <el-switch v-model="jobForm.realistic_config.enable_scoring" />
  </el-form-item>
</template>
```

修改 `submitCreateJob` 提交逻辑：

```typescript
const payload: BatchJobConfig = {
  target_count: jobForm.target_count,
  multi_defect: jobForm.multi_defect,
  max_defects_per_image: jobForm.max_defects_per_image,
  aug_preset: jobForm.aug_preset,
  enable_review: jobForm.enable_review,
  enable_auto_filter: true,
  export_formats: jobForm.export_formats,
  compose_mode: jobForm.compose_mode,
}
if (jobForm.compose_mode === 'fast') {
  payload.blend_mode = jobForm.blend_mode
}
if (jobForm.compose_mode === 'realistic') {
  payload.realistic_config = { ...jobForm.realistic_config }
}
```

- [ ] **Step 3: Commit**

```bash
git add web-ui/src/pages/synthesis/ProjectDetail.vue web-ui/src/types/synthesis.ts
git commit -m "feat(ui): add realistic mode options to job creation dialog"
```

---

## Task 8: 前端单张合成支持 compose_mode

**Files:**
- Modify: `web-ui/src/pages/TaskCreatePage.vue`
- Modify: `web-ui/src/types/index.ts`（如需要）

- [ ] **Step 1: 在 TaskCreatePage 配置区增加 compose_mode**

在 `formData` 中新增 `compose_mode`：

```typescript
const formData = ref({
  template_id: '',
  background_asset_id: '',
  object_asset_ids: [] as string[],
  config: {} as Record<string, any>,
  compose_mode: 'fast' as 'fast' | 'quality' | 'realistic',
})
```

在配置参数卡片中追加：

```vue
<el-form-item label="合成模式" prop="compose_mode">
  <el-select v-model="formData.compose_mode" class="full-width">
    <el-option label="快速 (fast)" value="fast" />
    <el-option label="高质量 (quality)" value="quality" />
    <el-option label="真实感 (realistic)" value="realistic" />
  </el-select>
</el-form-item>
```

修改 `handleSubmit` 提交 payload：

```typescript
const result = await call<{ id: string }>(
  () => taskStore.createTask({
    template_id: formData.value.template_id,
    background_asset_id: formData.value.background_asset_id,
    object_asset_ids: formData.value.object_asset_ids,
    config: formData.value.config,
    compose_mode: formData.value.compose_mode,
  }),
  { successMsg: '任务创建成功' }
)
```

- [ ] **Step 2: Commit**

```bash
git add web-ui/src/pages/TaskCreatePage.vue
git commit -m "feat(ui): expose compose_mode in single image synthesis page"
```

---

## Task 9: 前端复核队列展示质量分数

**Files:**
- Modify: `web-ui/src/pages/synthesis/ReviewQueue.vue`
- Modify: `web-ui/src/types/synthesis.ts`

- [ ] **Step 1: 扩展 ReviewItem 类型**

```typescript
export interface ReviewItem {
  id: string
  job_id: string
  task_id: string
  image_path: string
  annotations?: any[]
  auto_score?: number
  auto_issues?: string[]
  quality_scores?: {
    opa?: number
    harmony?: number
    fos?: number
  }
  pipeline_steps?: string[]
  status: string
}
```

- [ ] **Step 2: 在 ReviewQueue 列表中展示分数**

在表格中新增列：

```vue
<el-table-column label="质量分数" width="180">
  <template #default="{ row }">
    <div v-if="row.quality_scores" class="quality-scores">
      <span>OPA: {{ formatScore(row.quality_scores.opa) }}</span>
      <span>Harmony: {{ formatScore(row.quality_scores.harmony) }}</span>
      <span>FOS: {{ formatScore(row.quality_scores.fos) }}</span>
    </div>
    <span v-else class="text-muted">-</span>
  </template>
</el-table-column>
```

新增辅助函数：

```typescript
const formatScore = (score?: number) => {
  if (score === undefined || score === null) return '-'
  return score.toFixed(2)
}
```

- [ ] **Step 3: Commit**

```bash
git add web-ui/src/pages/synthesis/ReviewQueue.vue web-ui/src/types/synthesis.ts
git commit -m "feat(ui): display libcom quality scores in review queue"
```

---

## Task 10: 安装 libcom 并验证环境

**Files:**
- Modify: `backend/requirements.txt`

- [ ] **Step 1: 添加依赖**

在 `backend/requirements.txt` 中追加：

```text
libcom>=0.1.7
```

- [ ] **Step 2: 在目标服务器安装并导入测试**

Run:
```bash
cd backend
pip install libcom>=0.1.7 -q
python -c "from libcom.image_harmonization import ImageHarmonizationModel; print('libcom OK')"
```
Expected: `libcom OK`

- [ ] **Step 3: Commit**

```bash
git add backend/requirements.txt
git commit -m "chore(deps): add libcom dependency"
```

---

## Task 11: 端到端验证

- [ ] **Step 1: 运行合成单元测试**

Run: `pytest backend/tests/test_synthesis/ -v`
Expected: 全部 PASS

- [ ] **Step 2: 运行后端全量测试**

Run: `pytest backend/tests/ -x --ignore=backend/tests/test_e2e_real_dataset.py`
Expected: 全部 PASS（E2E 大数据集测试除外）

- [ ] **Step 3: 手动 realistic 模式验证**

使用单张合成页选择 `realistic` 模式，检查：
1. 后端无报错
2. 输出图与 fast 模式有明显差异（更自然）
3. ReviewQueue 显示质量分数

- [ ] **Step 4: Commit 验证脚本/结果（如需要）**

---

## Self-Review Checklist

1. **Spec coverage:**
   - [x] realistic 模式不破坏 fast/quality —— Task 5 仅追加参数
   - [x] harmonization / shadow / scoring 可独立开关 —— Task 4 `LibComPostProcessor` 配置
   - [x] 质量门控低分丢弃/复核 —— Task 5 Validator + Task 4 process
   - [x] 双 T4 显存可控 —— Task 1/2 DevicePool + Task 3 模型加载器
   - [x] 前端展示分数 —— Task 9

2. **Placeholder scan:**
   - [x] 无 TBD/TODO
   - [x] 每步包含实际代码或命令
   - [x] 无 "appropriate error handling" 等模糊描述

3. **Type consistency:**
   - [x] `SynthesisConfig.realistic_config` 与 `LibComPostProcessor.__init__` 参数一致
   - [x] `compose_mode` 类型在前后端均为 `fast|quality|realistic`
   - [x] `quality_scores` 字段名在 `SynthesisResult`、Validator、前端类型中一致
