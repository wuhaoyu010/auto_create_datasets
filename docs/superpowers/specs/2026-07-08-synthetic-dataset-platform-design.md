# 合成数据集生成平台 - 设计文档

**创建日期**: 2026-07-08
**状态**: 设计评审中
**作者**: AI 辅助设计

---

## 1. 项目概述

### 1.1 核心目标

通过已有的 CVAT 格式数据集提取缺陷样本，结合现场采集的无缺陷背景图，利用合成技术批量生成包含合理缺陷的合成图像，并自动生成标注，最终导出为多种训练格式（YOLO/COCO/CVAT/Pascal VOC）的数据集。

### 1.2 用户场景

1. **缺陷样本提取**：用户上传 CVAT 标注的缺陷数据集（支持 box/polygon/OBB），系统自动抠出缺陷样本并分类存储。
2. **背景图采集**：用户上传现场拍摄的无缺陷样本图片（或从 CVAT 数据集自动分离无标注图）。
3. **批量合成**：用户指定目标数量，系统将缺陷样本与背景图进行不重样、随机且合理的合成，并应用光照/四季/天气等增强效果提升模型鲁棒性。
4. **质量审核**：可选启用 Qwen3-VL 自动初筛，可选启用人工复核队列。
5. **数据集导出**：将审核通过的合成图打包为多种格式的训练数据集，支持 train/val/test 划分。

### 1.3 关键约束

- **不重样**：同一 (背景图, 缺陷样本) 组合不重复使用。
- **随机且合理**：放置位置需满足边界约束、重叠约束、尺寸比例约束。
- **自动标注**：合成时记录缺陷放置坐标，省去人工标注。
- **多缺陷支持**：单张图可插入多个不同类型的缺陷。
- **格式完整**：YOLO/COCO/CVAT/Pascal VOC 四种格式均完整支持。

---

## 2. 架构设计

### 2.1 整体架构

```
backend/core/
├── project/                    # 项目级管理
│   ├── manager.py              # 项目CRUD、版本管理
│   └── models.py               # Project, ClassSchema, DatasetVersion
│
├── asset_library/              # 素材库
│   ├── defect_store.py         # 缺陷样本管理（抠出+分类）
│   ├── background_store.py     # 背景图管理（独立上传+CVAT分离）
│   └── importer.py             # CVAT导入器（支持box/polygon/OBB）
│
├── augmentation/               # 数据增强引擎
│   ├── engine.py               # Albumentations管线封装
│   └── presets.py              # 季节/光照/天气预设
│
├── synthesis/                  # 合成引擎
│   ├── engine.py               # 单图合成编排
│   ├── composer.py             # 多缺陷单图合成
│   ├── validator.py            # 合成结果验证
│   ├── tracker.py              # 组合去重跟踪器
│   ├── obb_handler.py          # OBB旋转感知插入
│   └── placement/              # 放置策略
│       ├── strategy.py         # PlacementStrategy接口
│       ├── constraints.py      # 边界/遮挡/尺寸约束
│       └── region_proposal.py  # 候选区域生成
│
├── review/                     # 审核模块
│   ├── auto_screener.py        # Qwen3-VL自动初筛（可选）
│   ├── manual_queue.py         # 人工复核队列管理
│   └── models.py               # ReviewItem数据模型
│
├── batch_job/                  # 批量作业管理
│   ├── manager.py              # 创建/暂停/恢复/查询
│   ├── worker.py               # 单个子任务执行
│   ├── tracker.py              # 进度跟踪
│   └── models.py               # BatchJob, SubTask
│
├── dataset_export/             # 数据集导出
│   ├── exporter.py             # 导出编排
│   ├── formatters/             # 格式化器
│   │   ├── yolo.py             # YOLO格式
│   │   ├── coco.py             # COCO格式（完整版）
│   │   ├── cvat.py             # CVAT XML格式
│   │   └── voc.py              # Pascal VOC格式
│   ├── splitter.py             # train/val/test划分
│   └── packager.py             # 打包成ZIP
│
├── orchestrator/               # 编排核心（精简）
│   └── context.py              # 任务上下文
│
├── backends/                   # 模型后端（保留现有）
│   ├── sam2_backend.py
│   ├── anydoor_backend.py
│   ├── lama_backend.py
│   └── qwenvl_backend.py
│
└── utils/                      # 工具
    ├── cvat_parser.py          # +OBB解析
    └── storage.py
```

### 2.2 端到端数据流

```
CVAT上传 → asset_library.importer抠缺陷 → defect_store存储
         → asset_library.importer分离无标注图 → background_store存储
                                                                    ↓
批量合成 → batch_job.manager创建作业 → batch_job.worker执行:
            1. background_store随机选背景（去重）
            2. augmentation.engine增强背景（光照/四季/天气）
            3. defect_store随机选缺陷（tracker去重）
            4. sam2_backend精细分割（如需）
            5. synthesis.placement寻找合理放置位置
            6. anydoor_backend插入（obb_handler处理OBB）
            7. lama_backend修补边缘
            8. synthesis.validator验证合成结果
            9. 记录放置坐标→自动标注
                                                                    ↓
         → review.auto_screener (可选Qwen3-VL初筛)
         → review.manual_queue (可选人工复核)
                                                                    ↓
         → dataset_export.exporter:
            1. 收集所有审核通过的合成图+标注
            2. splitter划分train/val/test
            3. formatters输出YOLO/COCO/CVAT/VOC
            4. packager打包ZIP下载
            5. 创建DatasetVersion版本记录
```

### 2.3 存储分层结构

```
storage/
├── projects/{project_id}/
│   ├── defects/           # 缺陷样本PNG（按类别分子目录）
│   │   ├── smoking/
│   │   ├── smoke/
│   │   └── fire/
│   ├── backgrounds/       # 背景图
│   ├── synthesized/       # 合成结果（待审核）
│   ├── reviewed/          # 审核通过
│   └── exports/           # 导出的数据集版本
│       ├── v1.0/
│       └── v2.0/
```

---

## 3. 模块详细设计

### 3.1 项目与类别管理（project/）

#### 数据模型

```python
@dataclass
class ClassSchema:
    """类别定义 - 跨导出格式统一管理"""
    class_id: int          # YOLO需要的连续ID
    name: str              # 如 "smoking", "smoke", "fire"
    color: str             # 可视化颜色 "#FF0000"
    annotation_type: str   # "box" | "polygon" | "obb"

@dataclass
class Project:
    """合成项目 - 一个完整的数据集生成任务"""
    project_id: str
    name: str
    class_schema: List[ClassSchema]
    created_at: datetime
    status: str  # active | archived

@dataclass
class DatasetVersion:
    """数据集版本快照 - 每次导出生成一个版本"""
    version_id: str
    project_id: str
    version_tag: str
    total_images: int
    split_config: dict
    export_formats: List[str]
    created_at: datetime
    file_path: str
```

#### 接口

- `ProjectManager.create_project(name, class_schema) -> Project`
- `ProjectManager.get_project(project_id) -> Project`
- `ProjectManager.list_projects() -> List[Project]`
- `ProjectManager.create_version(...) -> DatasetVersion`
- `ProjectManager.list_versions(project_id) -> List[DatasetVersion]`

### 3.2 素材库（asset_library/）

#### 缺陷样本管理

```python
@dataclass
class DefectSample:
    """缺陷样本 - 从CVAT标注抠出的对象"""
    defect_id: str
    project_id: str
    source_image_path: str
    source_annotation: dict
    extracted_png_path: str      # 抠出的PNG（带alpha）
    class_name: str
    annotation_type: str         # box/polygon/obb
    angle: float = 0.0           # OBB旋转角度
    width: int = 0
    height: int = 0
    metadata: dict = field(default_factory=dict)
```

#### 背景图管理

```python
@dataclass
class BackgroundImage:
    """背景图 - 无缺陷的正常场景图"""
    bg_id: str
    project_id: str
    image_path: str
    width: int
    height: int
    source: str  # "cvat_separated" | "independent_upload"
    metadata: dict = field(default_factory=dict)
```

#### CVAT导入器

- 支持标注类型：`box`（水平框）、`polygon`（多边形）、`box with rotation`（OBB旋转框）
- 自动分离：有标注图 → 抠出缺陷样本；无标注图 → 作为背景图
- 关键点（keypoint）：暂不抠出独立样本，仅记录坐标用于后续增强

```python
class CVATImporter:
    def import_zip(self, zip_path: str, project_id: str) -> ImportResult:
        # 1. 解压ZIP
        # 2. 解析annotations.xml（含OBB rotation属性）
        # 3. 有标注图 → defect_store.add（抠出缺陷样本）
        # 4. 无标注图 → background_store.add
        # 5. 返回导入统计
```

### 3.3 数据增强引擎（augmentation/）

基于 Albumentations 库，提供三类预设：

#### 四季色调预设
- **SPRING**: 轻微提亮饱和度，色相微调
- **SUMMER**: 高饱和度，明亮
- **AUTUMN**: 降饱和度，偏暖色相
- **WINTER**: 高亮度，低饱和度

#### 光照效果预设
- **DAYLIGHT**: 正常光照随机变化
- **GOLDEN_HOUR**: 暖色调高亮度
- **LOW_LIGHT**: 降亮度+噪点模拟低照度
- **BACKLIGHT**: 阴影+逆光

#### 天气/低照度预设
- **RAIN**: 雨滴+模糊
- **FOG**: 雾霾效果
- **NIGHT**: 大幅降亮度+降饱和度+噪点

```python
class AugmentationEngine:
    def augment(self, image: np.ndarray) -> Tuple[np.ndarray, dict]:
        """增强背景图，返回增强图+变换参数"""
        result = self.pipeline(image=image)
        return result["image"], result.get("params", {})
```

### 3.4 合成引擎（synthesis/）

#### 放置策略（核心）

借鉴 CACP、Depth-Copy-Paste、3D Copy-Paste 等学术方案：

```python
class PlacementStrategy(ABC):
    @abstractmethod
    def find_placement(
        self, 
        background: np.ndarray, 
        defect: DefectSample,
        existing_placements: List[Placement] = None
    ) -> Optional[Placement]:
        pass

@dataclass
class PlacementConstraints:
    margin_ratio: float = 0.05        # 边界安全间距
    max_overlap_ratio: float = 0.3    # 与已有目标最大重叠
    min_scale: float = 0.3            # 最小缩放
    max_scale: float = 2.0            # 最大缩放
    depth_aware: bool = True          # 深度感知缩放
```

**SmartPlacementStrategy** 算法：
1. 生成候选区域（网格采样+随机偏移，50个候选）
2. 过滤不合规候选：
   - 边界检查：不截断，留 margin_ratio 安全间距
   - 重叠检查：与已有目标 IoU ≤ max_overlap_ratio
   - 尺寸检查：缩放比例在 [min_scale, max_scale] 范围
3. 从合规候选中随机选取

#### OBB 旋转感知插入

```python
class OBBHandler:
    def insert_obb(self, background, defect_png, placement, angle):
        """保持旋转角度插入，返回OBB坐标"""
        # 1. 旋转缺陷PNG到目标角度
        # 2. 计算旋转后边界框（OBB坐标：cx, cy, w, h, angle）
        # 3. Alpha混合插入
        # 4. 返回合成图+OBB标注
```

#### 单图多缺陷合成

```python
class SynthesisComposer:
    def compose(
        self,
        background: np.ndarray,
        defects: List[DefectSample],
        aug_config: AugmentationConfig,
        placement_config: PlacementConstraints
    ) -> SynthesisResult:
        # 1. 增强背景
        augmented_bg, _ = self.aug_engine.augment(background)
        
        # 2. 逐个插入缺陷（支持多缺陷）
        result_image = augmented_bg.copy()
        annotations = []
        
        for defect in defects:
            # 寻找放置位置（考虑已有放置）
            placement = self.placer.find_placement(result_image, defect, existing=annotations)
            if placement is None:
                continue
            
            # 插入
            if defect.annotation_type == "obb":
                result_image, obb_coords = self.obb_handler.insert_obb(...)
                annotations.append(Annotation(type="obb", coords=obb_coords, ...))
            else:
                result_image, mask = self.anydoor.insert(...)
                result_image = self.lama.repair(result_image)
                bbox = self._mask_to_bbox(mask)
                annotations.append(Annotation(type="box", coords=bbox, ...))
        
        return SynthesisResult(image=result_image, annotations=annotations)
```

#### 组合去重跟踪器

```python
class CombinationTracker:
    """确保 (背景, 缺陷) 组合不重复"""
    def is_used(self, bg_id: str, defect_id: str) -> bool
    def mark_used(self, bg_id: str, defect_id: str)
    def reset(self, project_id: str)
```

#### 合成结果验证

```python
class SynthesisValidator:
    """借鉴Roboflow Health Check"""
    def validate(self, result: SynthesisResult) -> ValidationResult:
        # 1. 标注在图像边界内
        # 2. 图像-标注配对完整
        # 3. class_id一致性
        # 4. 无重复样本
```

### 3.5 批量作业管理（batch_job/）

借鉴 Roboflow Batch Processing：

#### 数据模型

```python
@dataclass
class BatchJob:
    job_id: str
    project_id: str
    total_tasks: int
    completed: int = 0
    failed: int = 0
    running: int = 0
    pending: int = 0
    status: str = "pending"  # pending|running|paused|completed|failed
    config: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)

@dataclass
class SubTask:
    task_id: str
    job_id: str
    background_id: str
    defect_ids: List[str]
    status: str = "pending"
    result_path: str = None
    error: str = None
```

#### 作业管理器

```python
class BatchJobManager:
    async def create_job(self, project_id, target_count, config) -> BatchJob:
        # 1. 计算可用组合数
        max_combinations = bg_count * defect_count
        if target_count > max_combinations:
            raise ValueError(...)
        # 2. 生成子任务（组合去重）
        # 3. 持久化
        # 4. 启动worker
    
    async def pause_job(self, job_id: str)
    async def resume_job(self, job_id: str)
    async def get_progress(self, job_id: str) -> BatchProgress
```

#### 子任务生成（去重）

```python
def _generate_subtasks(self, project_id, count, config):
    tracker = CombinationTracker()
    for i in range(count):
        # 随机选背景和缺陷（去重）
        bg = await self.bg_store.get_random(project_id)
        defect = await self.defect_store.get_random(project_id)
        while tracker.is_used(bg.bg_id, defect.defect_id):
            bg = await self.bg_store.get_random(project_id)
            defect = await self.defect_store.get_random(project_id)
        tracker.mark_used(bg.bg_id, defect.defect_id)
        
        # 多缺陷模式
        defect_ids = [defect.defect_id]
        if config.multi_defect:
            extra = random.randint(0, config.max_defects_per_image - 1)
            for _ in range(extra):
                extra_defect = await self.defect_store.get_random(project_id, exclude=set(defect_ids))
                if extra_defect and not tracker.is_used(bg.bg_id, extra_defect.defect_id):
                    tracker.mark_used(bg.bg_id, extra_defect.defect_id)
                    defect_ids.append(extra_defect.defect_id)
        
        subtasks.append(SubTask(...))
```

### 3.6 审核模块（review/）

#### 自动初筛（可选）

```python
class AutoScreener:
    async def screen(self, result: SynthesisResult) -> ScreenResult:
        score = await self.qwenvl.review(result.image, "评估合成真实性")
        if score >= self.threshold:
            return ScreenResult(decision="auto_approve", score=score)
        elif score < self.reject_threshold:
            return ScreenResult(decision="auto_reject", score=score)
        else:
            return ScreenResult(decision="manual_review", score=score)
```

#### 人工复核队列

- 通过/拒绝操作
- 支持评论
- 分页列表查询
- 图片预览 + 标注可视化

### 3.7 数据集导出（dataset_export/）

#### 导出器

```python
class DatasetExporter:
    async def export(
        self,
        project_id: str,
        job_id: str,
        formats: List[str],
        split: SplitConfig = None,
        version_tag: str = None
    ) -> DatasetVersion:
        # 1. 收集审核通过的合成图+标注
        # 2. 划分train/val/test
        # 3. 按格式生成
        # 4. 打包ZIP
        # 5. 创建版本记录
```

#### 格式化器

| 格式 | 目录结构 | 标注文件 |
|------|---------|---------|
| YOLO | images/{split}/, labels/{split}/ | data.yaml + .txt |
| COCO | images/, annotations/ | instances_{split}.json（完整segmentation） |
| CVAT | images/, annotations.xml | XML（可导回CVAT） |
| Pascal VOC | JPEGImages/, Annotations/, ImageSets/Main/ | 每图一个.xml |

---

## 4. 前端页面结构

### 4.1 路由设计

```
/datasets/projects          - 项目列表页
/datasets/projects/:id      - 项目详情（含素材库管理）
/datasets/jobs              - 批量作业列表
/datasets/jobs/:id          - 作业详情（实时进度Dashboard）
/datasets/review/:projectId - 人工复核队列
/datasets/export/:jobId     - 导出向导
```

### 4.2 页面组件

**项目列表页**：`a-table` 展示项目，含新建项目按钮

**项目详情页**：`a-tabs` 分页
- 缺陷样本库（`a-grid` 卡片展示，支持上传 CVAT）
- 背景图库（`a-upload` 批量上传 + CVAT 分离展示）
- 类别管理（`a-table` 可编辑表格）

**批量作业 Dashboard**：`a-progress` + `a-statistic` + `a-table`
- 实时进度条（completed/failed/running/pending）
- 子任务列表（状态、缩略图、错误信息）
- 暂停/恢复按钮

**人工复核队列**：`a-list` + 图片预览
- 左右分栏：左图右标注
- 通过/拒绝按钮 + 评论框

**导出向导**：`a-steps` 分步
- Step1: 选择格式（多选 YOLO/COCO/CVAT/VOC）
- Step2: 是否划分 train/val/test
- Step3: 版本标签
- Step4: 生成 + 下载

---

## 5. API 设计

### 5.1 项目管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/projects/` | 创建项目 |
| GET | `/api/v1/projects/` | 项目列表 |
| GET | `/api/v1/projects/{id}` | 项目详情 |
| PUT | `/api/v1/projects/{id}` | 更新项目 |
| DELETE | `/api/v1/projects/{id}` | 删除项目 |

### 5.2 素材管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/projects/{id}/import-cvat` | 上传 CVAT ZIP 导入缺陷样本 |
| POST | `/api/v1/projects/{id}/backgrounds/upload` | 批量上传背景图 |
| GET | `/api/v1/projects/{id}/defects` | 缺陷样本列表（支持类别过滤） |
| GET | `/api/v1/projects/{id}/backgrounds` | 背景图列表 |
| DELETE | `/api/v1/projects/{id}/defects/{defect_id}` | 删除缺陷样本 |
| DELETE | `/api/v1/projects/{id}/backgrounds/{bg_id}` | 删除背景图 |

### 5.3 批量作业

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/jobs/` | 创建批量作业 |
| GET | `/api/v1/jobs/` | 作业列表 |
| GET | `/api/v1/jobs/{id}` | 作业详情（含进度） |
| POST | `/api/v1/jobs/{id}/pause` | 暂停作业 |
| POST | `/api/v1/jobs/{id}/resume` | 恢复作业 |
| GET | `/api/v1/jobs/{id}/tasks` | 子任务列表 |
| GET | `/api/v1/jobs/{id}/progress` | 实时进度（轮询） |

### 5.4 审核

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/review/{project_id}/pending` | 待复核列表 |
| POST | `/api/v1/review/{item_id}/approve` | 通过 |
| POST | `/api/v1/review/{item_id}/reject` | 拒绝 |

### 5.5 数据集导出

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/export/` | 创建导出任务 |
| GET | `/api/v1/export/{version_id}` | 导出版本详情 |
| GET | `/api/v1/export/{version_id}/download` | 下载 ZIP |
| GET | `/api/v1/projects/{id}/versions` | 项目版本列表 |

---

## 6. 数据库设计

### 6.1 SQLite 表结构

```sql
-- 项目表
CREATE TABLE projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    class_schema TEXT NOT NULL,  -- JSON
    status TEXT DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 缺陷样本表
CREATE TABLE defect_samples (
    defect_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    source_image_path TEXT,
    source_annotation TEXT,      -- JSON
    extracted_png_path TEXT,
    class_name TEXT NOT NULL,
    annotation_type TEXT,        -- box/polygon/obb
    angle REAL DEFAULT 0,
    width INTEGER,
    height INTEGER,
    metadata TEXT,               -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(project_id)
);

-- 背景图表
CREATE TABLE background_images (
    bg_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    image_path TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    source TEXT,                 -- cvat_separated | independent_upload
    metadata TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(project_id)
);

-- 批量作业表
CREATE TABLE batch_jobs (
    job_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    total_tasks INTEGER,
    completed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    running INTEGER DEFAULT 0,
    pending INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    config TEXT,                 -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(project_id)
);

-- 子任务表
CREATE TABLE subtasks (
    task_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    background_id TEXT NOT NULL,
    defect_ids TEXT NOT NULL,    -- JSON array
    status TEXT DEFAULT 'pending',
    result_path TEXT,
    error TEXT,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (job_id) REFERENCES batch_jobs(job_id)
);

-- 审核项表
CREATE TABLE review_items (
    item_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    image_path TEXT NOT NULL,
    annotations TEXT NOT NULL,   -- JSON
    auto_score REAL,
    auto_issues TEXT,            -- JSON
    status TEXT DEFAULT 'pending',
    manual_reviewer TEXT,
    manual_comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 数据集版本表
CREATE TABLE dataset_versions (
    version_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_tag TEXT,
    total_images INTEGER,
    split_config TEXT,           -- JSON
    export_formats TEXT,         -- JSON
    file_path TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(project_id)
);
```

---

## 7. 借鉴的成熟方案

### 7.1 Roboflow
- **Workflows + Batch Processing**：批量作业管理、进度监控、暂停/恢复机制
- **Health Check**：合成结果数据验证
- **多格式导出**：YOLO/COCO/VOC 统一导出接口

### 7.2 FiftyOne (Voxel51)
- **Dataset → Sample → Versioning** 模型：项目/版本快照管理
- **存储分层**：staging/synthesized/reviewed/exported 四层存储

### 7.3 学术方案
- **CACP (Class-Aware Copy-Paste)**：类别感知放置策略
- **Depth-Copy-Paste**：深度感知缩放
- **3D Copy-Paste**：3D 空间合理性约束
- **BootPlace**：检测 transformer 候选区域生成（简化版）

### 7.4 Albumentations
- 专业数据增强库，提供四季/光照/天气预设

---

## 8. 假设与决策

### 8.1 假设
1. 缺陷样本从 CVAT 标注中抠出后可直接复用（PNG 带 alpha 通道）
2. SAM2 用于对未抠出的 box 标注进行精细分割
3. AnyDoor 用于对象插入时的光照/颜色融合
4. LaMa 用于插入后的边缘修补
5. Qwen3-VL 用于合成图真实性评估（可选）
6. 后端部署在 10.110.3.158 服务器，前端通过本地 dev server 开发

### 8.2 决策
1. **存储方案**：本地文件系统分层存储（非 MinIO），简化部署
2. **数据库**：SQLite（现有），未来可迁移 PostgreSQL
3. **增强库**：Albumentations（成熟、高性能）
4. **前端框架**：Vue 3 + Ant Design Vue（与现有项目一致）
5. **并发模型**：asyncio + 可配置并发数的 worker 池
6. **关键点标注**：暂不抠出独立样本，仅记录坐标用于增强

---

## 9. 验证步骤

### 9.1 单元测试
- 每个模块独立测试（defect_store, background_store, placement, composer, validator 等）
- 覆盖率 ≥ 80%

### 9.2 集成测试
- CVAT 导入 → 缺陷抠出 → 背景分离 完整流程
- 批量作业创建 → 子任务执行 → 进度查询
- 合成 → 审核 → 导出 完整流程

### 9.3 E2E 测试
- 使用 dataset_3886 和 dataset_3882 真实数据集
- 验证 box/polygon/OBB 三种标注类型
- 验证四种导出格式正确性
- 验证组合去重（同一 bg+defect 不重复）
- 验证放置约束（边界/重叠/尺寸）

### 9.4 前端验证
- 项目 CRUD
- CVAT 上传 + 素材浏览
- 批量作业创建 + 实时进度
- 人工复核流程
- 导出向导 + 下载

---

## 10. 后续扩展

1. **DVC 集成**：数据集版本控制
2. **MinIO 对象存储**：大规模存储迁移
3. **Celery + Redis**：分布式任务队列
4. **关键点标注支持**：完整 keypoint 抠出与合成
5. **模型预加载**：减少首次推理延迟
6. **查询分页**：大数据量列表优化
