# libcom 真实感合成增强设计文档

## 背景与目标

当前合成平台在 `fast` 模式下本质仍是“复制粘贴”，`seamless` 模式仅做了 LAB 亮度部分匹配与边界 Poisson 融合，无法解决前景/背景之间的光照、色彩、阴影不一致问题。`quality` 模式（AnyDoor）效果较好但速度慢且缺乏后续质量门控。

本设计引入 [libcom](https://github.com/bcmi/libcom) 的图像和谐化、阴影生成、放置评估、质量评分等能力，新增 **`realistic` 合成模式**，在不破坏现有 `fast` / `quality` 模式的前提下，将合成图的真实感提升到“看不出明显不符合常理”的级别。

## 设计原则

1. **向后兼容**：现有 `fast`（alpha/seamless）与 `quality`（AnyDoor）模式行为不变。
2. **可开关**：每个 libcom 子模块（harmonization / shadow / scoring）均可独立启用或禁用。
3. **质量优先**：质量门控不合格的图片宁愿丢弃或进复核队列，也不进入训练集。
4. **显存可控**：在双卡 Tesla T4（单卡 15GB）环境下，通过 DevicePool 分时/分卡加载模型，避免 OOM。
5. **可观测**：前端展示每步中间结果与质量分数，便于人工确认。

## 术语

| 术语 | 含义 |
|------|------|
| `realistic` 模式 | 本设计新增合成模式，在现有混合结果上追加 libcom 后处理 |
| Harmonization | 图像和谐化，调整前景光照/色彩以匹配背景 |
| Shadow Generation | 为前景物体生成与背景一致的阴影 |
| OPA | Object Placement Assessment，放置合理性评分 |
| FOS | Foreground Object Search，前景/背景几何语义兼容性评分 |
| FOPA | Fast Object Placement Assessment，全图放置热图 |

## 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                     现有合成流程（不变）                       │
│  背景 + 缺陷  →  SmartPlacement  →  alpha/seamless/AnyDoor   │
└──────────────────────┬──────────────────────────────────────┘
                       │  realistic 模式启用时
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   LibComPostProcessor                        │
│  1. Harmonization (PCTNet)                                   │
│  2. Shadow Generation (GPSDiffusion，采样择优)                │
│  3. Quality Scoring (Harmony + OPA + FOS)                    │
│  4. Gate：低于阈值 → 重试/丢弃/进复核队列                      │
└─────────────────────────────────────────────────────────────┘
```

## 模块设计

### 1. 后端封装 `backend/core/synthesis/libcom_pipeline.py`

新增 `LibComPostProcessor` 类，统一封装 libcom 模型调用。

```python
class LibComPostProcessor:
    def __init__(self, config: LibComConfig, device_pool: Optional[DevicePool] = None)
    def harmonize(self, image: np.ndarray, mask: np.ndarray, backend: str = "PCTNet") -> np.ndarray
    def generate_shadow(self, image: np.ndarray, mask: np.ndarray, samples: int = 5) -> np.ndarray
    def score_opa(self, image: np.ndarray, mask: np.ndarray) -> float
    def score_harmony(self, image: np.ndarray, mask: np.ndarray) -> float
    def score_fos(self, background: np.ndarray, foreground: np.ndarray, bbox: tuple) -> float
    def process(self, result: SynthesisResult, background: np.ndarray) -> SynthesisResult
```

**模型懒加载**：每个 libcom 模型首次使用时才加载，加载时通过 DevicePool 申请 GPU。

### 2. DevicePool 集成

复用并扩展现有 `backend/core/backends/device_pool.py`：

- `acquire(model_name, estimated_vram_mb, prefer_device=None)`：按显存余量自动分配到某个 GPU 或 CPU。
- `release(model_name)`：完成推理后释放显存。
- 单卡满载时自动回退到另一卡；双卡都满载时按用户配置允许 CPU 回退。

### 3. Composer 扩展

在 `backend/core/synthesis/composer.py` 的 `compose()` 中新增 `compose_mode="realistic"`：

1. 先走现有 `fast` 或 `quality` 混合流程得到初始图。
2. 若 `compose_mode == "realistic"` 且 `LibComPostProcessor` 可用：
   - 调用 `harmonize`（默认 PCTNet，可在配置中切换 LBM）。
   - 调用 `generate_shadow`（GPSDiffusion，默认采样 5 次，按 harmony 分数择优）。
   - 调用 `score_opa` / `score_harmony` / `score_fos` 打分。
   - 若总分低于阈值，尝试重抽放置/参数（最多 3 次）；仍不合格则标记为失败或进复核队列。
3. 将质量分数写入 `SynthesisResult.quality_scores`。

### 4. 放置策略增强（可选第二阶段）

`SmartPlacementStrategy` 增加 `use_fopa` 模式：

- 在随机候选中，使用 `OPAScoreModel` 对每个候选评分，选择最高分位置。
- FOPA 热图作为 heavier 特性，默认关闭，仅在单张快速验证或高质量批量作业中启用。

### 5. 数据模型扩展

```python
@dataclass
class SynthesisResult:
    # 现有字段保持不变
    quality_scores: Optional[dict] = None  # {"opa": 0.85, "harmony": 0.72, "fos": 0.68}
    pipeline_steps: Optional[list] = None  # 前端展示用
```

### 6. 配置扩展

`backend/config/model_paths.yaml` 新增 libcom 模型路径：

```yaml
libcom:
  pctnet_path: "/path/to/pctnet"
  lbm_path: "/path/to/lbm"  # 可选
  gpsdiffusion_path: "/path/to/gpsdiffusion"
  opa_path: "/path/to/opa"
  harmony_score_path: "/path/to/harmony"
  fos_path: "/path/to/fos"
  fopa_path: "/path/to/fopa"  # 可选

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

### 7. 前端变更

#### 创建作业对话框

在 `ProjectDetail.vue` 创建作业表单中新增：

- 合成模式：`fast` / `quality` / `realistic`
- `realistic` 模式展开高级选项：
  - 启用和谐化（默认开）
  - 启用阴影生成（默认开）
  - 阴影采样次数（默认 5）
  - 启用质量门控（默认开）
  - 最低 Harmony / OPA / FOS 分数

#### 单张合成页

在 `TaskCreatePage.vue` 模板配置中暴露 `compose_mode`。

#### 结果/复核页

- `ReviewQueue.vue` / `ReviewList.vue` 显示质量分数与不合格原因。
- 图片预览支持 Before/After 滑动对比。
- 展示合成管线步骤：原始混合 → Harmonization → Shadow → 最终。

## 显存与性能规划

| 模型 | 预估显存 | 建议放置 |
|------|---------|---------|
| PCTNet（harmonization） | ~2-3 GB | T4-0 |
| GPSDiffusion（shadow） | ~6-8 GB | T4-1 |
| OPA/FOS/Harmony 评分 | ~1-2 GB / 个 | 与 harmonization 共享 T4-0 |
| AnyDoor（quality 模式） | ~10-12 GB | 按需独占一张卡 |

**推理顺序**：Harmonization → Shadow → Scoring。Harmonization 完成后释放模型，再加载 Shadow，避免多模型同时驻留显存。批量作业中对同一张图串行执行，不同图片可并行。

## 错误处理与回退

| 场景 | 处理 |
|------|------|
| libcom 未安装/模型路径缺失 | realistic 模式自动 fallback 到 seamless，记录警告 |
| 单模型加载 OOM | DevicePool 尝试另一张卡，再失败则 CPU 回退（若配置允许） |
| shadow 生成效果差 | 采样多次，按 harmony 分数选最优；全部差则跳过 shadow 步骤 |
| 质量分数不达标 | 重试最多 3 次；仍不达标则标记失败或进复核队列 |

## 测试计划

1. **单元测试**：`backend/tests/test_synthesis/test_libcom_pipeline.py`
   - harmonize / shadow / score 接口正常
   - 低质量图被正确拦截
   - fallback 路径正常

2. **集成测试**：`backend/tests/test_synthesis/test_composer.py` 新增 realistic 模式用例
   - realistic 模式输出包含 quality_scores
   - 质量门控生效

3. **E2E 测试**：`backend/tests/test_e2e_synthesis_platform.py` 中增加 realistic 模式批次

4. **视觉验证**：人工抽查 50 张合成图，统计“明显不自然”比例。

## 文件变更清单

| 类型 | 路径 | 说明 |
|------|------|------|
| 新建 | `backend/core/synthesis/libcom_pipeline.py` | libcom 后处理封装 |
| 新建 | `backend/core/backends/libcom_backend.py` | 模型加载与 DevicePool 对接 |
| 修改 | `backend/core/synthesis/composer.py` | 新增 realistic 模式入口 |
| 修改 | `backend/core/synthesis/validator.py` | 新增质量分数校验 |
| 修改 | `backend/core/batch_job/worker.py` | 透传 realistic 配置 |
| 修改 | `backend/core/backends/device_pool.py` | 支持 CPU 回退与跨卡调度 |
| 修改 | `backend/core/config.py` | 新增 libcom 配置读取 |
| 修改 | `backend/config/model_paths.yaml` | 新增 libcom 路径 |
| 修改 | `web-ui/src/pages/synthesis/ProjectDetail.vue` | 创建作业新增 realistic 选项 |
| 修改 | `web-ui/src/pages/TaskCreatePage.vue` | 单张合成模式选择 |
| 修改 | `web-ui/src/pages/synthesis/ReviewQueue.vue` | 展示质量分数与原因 |
| 新建 | `backend/tests/test_synthesis/test_libcom_pipeline.py` | 单元测试 |

## 阶段划分建议

| 阶段 | 内容 | 目标 |
|------|------|------|
| 阶段 1 | DevicePool 多卡 + CPU 回退 + 模型预热 | 解决显存与启动效率 |
| 阶段 2 | 接入 PCTNet Harmonization | 消除前景/背景光照色彩不一致 |
| 阶段 3 | 接入 GPSDiffusion Shadow | 增加阴影真实感 |
| 阶段 4 | 接入 OPA/Harmony/FOS 评分与门控 | 自动过滤脏数据 |
| 阶段 5 | 前端管线可视化与分数展示 | 提升可观测性 |
| 阶段 6 | FOPA 放置优化（可选） | 进一步提升语义合理性 |

## 依赖

```text
libcom>=0.1.7
```

libcom 官方要求 Python 3.10 + PyTorch >= 2.6（Linux），需确认当前环境是否满足。

## 风险

1. **libcom 安装兼容性**：官方主要验证 Linux，Windows 环境可能需要额外适配。
2. **GPSDiffusion 不稳定**：需要多次采样 + 评分择优。
3. **批量生产速度下降**：realistic 模式单张耗时显著增加，需通过并行与缓存缓解。
4. **模型 checkpoint 下载**：首次部署需要下载多个模型，网络与存储需预留空间。
