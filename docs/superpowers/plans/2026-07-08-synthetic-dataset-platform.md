# 合成数据集生成平台 - 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重构现有系统为完整的合成数据集生成平台

**Architecture:** 8个领域模块 + 精简编排核心，SQLite持久化，Vue3+Element Plus前端

**Tech Stack:** Python 3.11+, FastAPI, SQLite, Albumentations, Vue 3, Element Plus, TypeScript

---

## Phase 1: 基础设施 - 数据库与存储

### Task 1: 扩展SQLite表结构
- Modify: `backend/api/models/store_sqlite.py` (_init_db方法末尾添加syn_*系列表)
- Test: `backend/tests/test_api/test_new_tables.py`
- 新增7张表: syn_projects, syn_defect_samples, syn_background_images, syn_batch_jobs, syn_subtasks, syn_review_items, syn_dataset_versions

### Task 2: 项目存储层
- Create: `backend/core/project/__init__.py`, `models.py`, `manager.py`
- Test: `backend/tests/test_project/test_manager.py`
- ProjectManager: create_project, get_project, list_projects, delete_project, create_version, list_versions

## Phase 2: 素材库

### Task 3: 缺陷样本存储
- Create: `backend/core/asset_library/__init__.py`, `defect_store.py`
- Test: `backend/tests/test_asset_library/test_defect_store.py`
- DefectStore: add, get, list_by_class, list_all, get_random(exclude_ids), count, delete

### Task 4: 背景图存储
- Create: `backend/core/asset_library/background_store.py`
- Test: `backend/tests/test_asset_library/test_background_store.py`
- BackgroundStore: add, get, list_all, get_random(exclude_ids), count, delete

### Task 5: CVAT导入器（含OBB支持）
- Create: `backend/core/asset_library/importer.py`
- Test: `backend/tests/test_asset_library/test_importer.py`
- CVATImporter: parse_xml(box/polygon/OBB), import_zip, _extract_defect, _create_background
- 支持rotation属性解析OBB旋转框

## Phase 3: 数据增强引擎

### Task 6: 增强预设与引擎
- Create: `backend/core/augmentation/__init__.py`, `presets.py`, `engine.py`
- Test: `backend/tests/test_augmentation/test_engine.py`
- SeasonPresets(SPRING/SUMMER/AUTUMN/WINTER)
- LightingPresets(DAYLIGHT/GOLDEN_HOUR/LOW_LIGHT/BACKLIGHT)
- WeatherPresets(RAIN/FOG/NIGHT)
- AugmentationEngine: augment(image) -> (augmented_image, params)

## Phase 4: 合成引擎

### Task 7: 放置策略
- Create: `backend/core/synthesis/__init__.py`, `placement/__init__.py`, `placement/constraints.py`, `placement/strategy.py`
- Test: `backend/tests/test_synthesis/test_placement.py`
- PlacementConstraints(margin_ratio, max_overlap_ratio, min_scale, max_scale)
- SmartPlacementStrategy: find_placement(背景, 缺陷宽高, existing) -> Placement
- 算法: 生成50候选 → 边界/重叠/尺寸过滤 → 随机选取

### Task 8: 组合去重跟踪器与合成验证器
- Create: `backend/core/synthesis/tracker.py`, `validator.py`
- Test: `backend/tests/test_synthesis/test_tracker_validator.py`
- CombinationTracker: is_used, mark_used, reset, count
- SynthesisValidator: validate(检查标注边界、配对完整、class一致性)

### Task 9: 合成编排器
- Create: `backend/core/synthesis/composer.py`
- Test: `backend/tests/test_synthesis/test_composer.py`
- SynthesisComposer: compose(背景, [(defect, png), ...]) -> SynthesisResult
- 支持多缺陷单图插入，Alpha混合

## Phase 5: 批量作业管理

### Task 10: 批量作业管理器
- Create: `backend/core/batch_job/__init__.py`, `models.py`, `manager.py`
- Test: `backend/tests/test_batch_job/test_manager.py`
- BatchJobManager: create_job(组合去重), pause_job, resume_job, get_progress, list_subtasks, update_subtask_status
- SynthesisConfig: target_count, multi_defect, max_defects_per_image, aug_preset

### Task 11: 批量作业Worker
- Create: `backend/core/batch_job/worker.py`
- Test: `backend/tests/test_batch_job/test_worker.py`
- BatchWorker: execute(SubTask) -> bool (加载背景→加载缺陷→合成→验证→保存)

## Phase 6: 审核模块

### Task 12: 人工复核队列
- Create: `backend/core/review/__init__.py`, `models.py`, `manual_queue.py`
- Test: `backend/tests/test_review/test_manual_queue.py`
- ManualReviewQueue: enqueue, list_pending, approve, reject, list_approved

## Phase 7: 数据集导出

### Task 13: 数据集导出器
- Create: `backend/core/dataset_export/__init__.py`, `splitter.py`, `packager.py`, `exporter.py`
- Create: `backend/core/dataset_export/formatters/__init__.py`, `yolo.py`, `coco.py`, `cvat.py`, `voc.py`
- Test: `backend/tests/test_dataset_export/test_exporter.py`
- DatasetSplitter: split(items, {train, val, test})
- YOLOFormatter: images/labels + data.yaml
- COCOFormatter: instances_{split}.json (完整字段)
- CVATFormatter: annotations.xml
- VOCFormatter: Annotations/*.xml + ImageSets
- Packager: pack(dir) -> zip
- DatasetExporter: export(project_id, job_id, items, formats, split_config, version_tag)

## Phase 8: API路由

### Task 14: 项目与素材API
- Create: `backend/api/routers/synthesis.py`
- Modify: `backend/api/main.py` (注册synthesis路由)
- Test: `backend/tests/test_api/test_synthesis_api.py`
- 路由: POST/GET /synthesis/projects/, POST import-cvat, POST backgrounds/upload, GET defects/backgrounds/stats

### Task 15: 批量作业与导出API
- Modify: `backend/api/routers/synthesis.py` (追加)
- Test: `backend/tests/test_api/test_synthesis_job_api.py`
- 路由: POST/GET /synthesis/jobs/, pause/resume/run, GET tasks
- 路由: GET /synthesis/review/{job_id}/pending, approve/reject
- 路由: POST /synthesis/export/, GET versions

## Phase 9: 前端UI

### Task 16: 前端API服务与路由
- Modify: `web-ui/src/services/api.ts` (添加synthesisAPI)
- Modify: `web-ui/src/router/index.ts` (添加/synthesis路由)
- Modify: `web-ui/src/components/NavBar.vue` (添加数据集合成入口)

### Task 17: 前端页面 - 项目列表与详情
- Create: `web-ui/src/layouts/SynthesisLayout.vue`
- Create: `web-ui/src/pages/synthesis/ProjectList.vue` (表格+新建对话框)
- Create: `web-ui/src/pages/synthesis/ProjectDetail.vue` (统计卡片+Tab: 缺陷库/背景库/批量合成)

### Task 18: 前端页面 - 作业详情、审核、导出
- Create: `web-ui/src/pages/synthesis/JobList.vue` (作业列表)
- Create: `web-ui/src/pages/synthesis/JobDetail.vue` (进度Dashboard+子任务表格+暂停/恢复)
- Create: `web-ui/src/pages/synthesis/ReviewQueue.vue` (图片预览+通过/拒绝)
- Create: `web-ui/src/pages/synthesis/ExportWizard.vue` (Steps: 格式选择→划分→版本→下载)

## Phase 10: 集成测试

### Task 19: E2E集成测试
- Create: `backend/tests/test_e2e_synthesis_platform.py`
- 测试完整流程: 创建项目→导入CVAT→创建作业→执行→导出
- 使用dataset_3886/dataset_3882真实数据验证
