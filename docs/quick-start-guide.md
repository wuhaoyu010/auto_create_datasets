# Auto Create Datasets 快速入门指南

**版本**: MVP v1.0
**更新日期**: 2026-07-07
**适用范围**: 数据集自动合成系统快速上手

---

## 目录

1. [系统概述](#系统概述)
2. [环境准备](#环境准备)
3. [快速启动](#快速启动)
4. [API接口测试](#api接口测试)
5. [前端界面使用](#前端界面使用)
6. [测试执行](#测试执行)
7. [常见问题](#常见问题)

---

## 一、系统概述

**Auto Create Datasets** 是一个自动数据集合成系统，支持从CVAT标注数据集自动提取对象，并在背景图中合成异常场景（如抽烟、烟雾等），生成YOLO和COCO格式的标注文件。

### 系统架构
```
┌─────────────────────────────────────────────────┐
│                  Web UI (Vue 3)                  │
│  任务创建 | 详情查看 | 复核队列 | 素材库管理      │
└─────────────────────────────────────────────────┘
                      ↕ WebSocket
┌─────────────────────────────────────────────────┐
│               FastAPI Backend                    │
│  HTTP API + WebSocket实时推送                    │
└─────────────────────────────────────────────────┘
                      ↕
┌─────────────────────────────────────────────────┐
│           Orchestrator (编排层)                  │
│  Context版本管理 + 顺序DAG执行 + 重试/fallback  │
└─────────────────────────────────────────────────┘
                      ↕
┌─────────────────────────────────────────────────┐
│             7个Plugin插件                        │
│  CVAT解析 | SAM2分割 | AnyDoor插入 | FLUX重绘   │
│  LaMa修补 | Qwen3-VL审核 | 标注生成             │
└─────────────────────────────────────────────────┘
                      ↕
┌─────────────────────────────────────────────────┐
│           ModelBackend (模型后端)                │
│  LocalBackend (本地推理) | RemoteBackend (远程) │
└─────────────────────────────────────────────────┘
```

### MVP功能特性
- ✅ **3个模板场景**: smoking（抽烟）、smoke（烟雾）、repair_edge（边缘修补）
- ✅ **完整流水线**: CVAT解析 → 对象提取 → 场景合成 → 审核 → 标注生成
- ✅ **实时进度推送**: WebSocket实时显示任务执行状态
- ✅ **人工复核流程**: 审核评分低于阈值触发人工复核
- ✅ **YOLO/COCO输出**: 自动生成标准标注格式文件

---

## 二、环境准备

### 2.1 系统要求

| 组件 | 要求 |
|-----|------|
| **操作系统** | Windows/Linux/MacOS |
| **Python** | 3.11+ |
| **Node.js** | 16+ |
| **内存** | 最小8GB（推荐16GB） |
| **GPU** | 可选（模型推理加速） |

### 2.2 安装依赖

#### Backend依赖安装
```bash
# 进入backend目录
cd backend

# 安装Python依赖（推荐使用虚拟环境）
pip install fastapi uvicorn pydantic pytest numpy pillow

# 或使用requirements.txt（如果存在）
pip install -r requirements.txt
```

#### Frontend依赖安装
```bash
# 进入web-ui目录
cd web-ui

# 安装Node.js依赖
npm install
```

### 2.3 目录结构检查

确认以下目录结构存在：

```
auto_create_datasets/
├── backend/          # 后端服务
│   ├── api/          # FastAPI应用
│   ├── core/         # 核心模块（backends、orchestrator、plugins）
│   ├── tests/        # 测试文件
│   └── config/       # 配置文件
├── web-ui/           # 前端应用（Vue 3 + TypeScript）
├── docker/           # Docker配置
└── docs/             # 文档
```

---

## 三、快速启动

### 3.1 启动API服务

#### 方式一：直接启动（开发模式）
```bash
cd backend
uvicorn api.main:app --host 0.0.0.0 --port 8080 --reload
```

**启动成功标志**:
```
INFO:     Uvicorn running on http://0.0.0.0:8080 (Press CTRL+C to quit)
INFO:     Started reloader process [12345]
INFO:     Started server process [12346]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

#### 方式二：检查服务健康
```bash
# 访问健康检查接口
curl http://localhost:8080/health

# 期望返回
{"status": "healthy"}
```

#### 方式三：查看API文档
在浏览器访问: http://localhost:8080/docs

### 3.2 启动前端服务

```bash
cd web-ui
npm run dev
```

**启动成功标志**:
```
  VITE v5.x.x  ready in xxx ms

  ➜  Local:   http://localhost:3000/
  ➜  Network: http://192.168.x.x:3000/
  ➜  press h + enter to show help
```

在浏览器访问: http://localhost:3000

### 3.3 启动服务总结

| 服务 | 启动命令 | 访问地址 | 文档 |
|-----|---------|---------|------|
| **Backend API** | `uvicorn api.main:app --host 0.0.0.0 --port 8080 --reload` | http://localhost:8080 | http://localhost:8080/docs |
| **Frontend UI** | `npm run dev` | http://localhost:3000 | - |

---

## 四、API接口测试

### 4.1 获取模板列表

```bash
curl http://localhost:8080/api/v1/templates/

# 期望返回（3个MVP模板）
[
  {
    "name": "smoking",
    "description": "抽烟异常检测",
    "nodes": ["cvat_parser", "sam2_segmenter", "anydoor_insert", ...]
  },
  {
    "name": "smoke",
    "description": "烟雾异常检测",
    "nodes": ["cvat_parser", "flux_inpaint", ...]
  },
  {
    "name": "repair_edge",
    "description": "边缘修补",
    "nodes": ["lama_repair", "label_generator"]
  }
]
```

### 4.2 创建任务

```bash
curl -X POST http://localhost:8080/api/v1/tasks/ \
  -H "Content-Type: application/json" \
  -d '{
    "template": "smoking",
    "background_ref": "backgrounds/bg_001.jpg",
    "object_ref": "objects/smoking_obj_001.png",
    "config": {
      "review_threshold": 0.8
    }
  }'

# 期望返回
{
  "task_id": "task_abc123",
  "status": "pending",
  "message": "任务创建成功"
}
```

### 4.3 查询任务状态

```bash
curl http://localhost:8080/api/v1/tasks/task_abc123/

# 期望返回（任务执行中）
{
  "task_id": "task_abc123",
  "status": "running",
  "template": "smoking",
  "progress": {
    "current_node": "anydoor_insert",
    "nodes_completed": ["cvat_parser", "sam2_segmenter"],
    "total_nodes": 7,
    "percentage": 42
  },
  "result_refs": null
}
```

### 4.4 查询任务结果（完成后）

```bash
curl http://localhost:8080/api/v1/tasks/task_abc123/

# 期望返回（任务已完成）
{
  "task_id": "task_abc123",
  "status": "completed",
  "template": "smoking",
  "progress": {
    "percentage": 100
  },
  "result_refs": {
    "final_image": "results/task_abc123_final.jpg",
    "yolo_label": "results/task_abc123_yolo.txt",
    "coco_label": "results/task_abc123_coco.json"
  },
  "review": {
    "score": 0.85,
    "decision": "auto_approve",
    "issues": []
  }
}
```

### 4.5 导入CVAT数据集

```bash
curl -X POST http://localhost:8080/api/v1/datasets/import/ \
  -H "Content-Type: multipart/form-data" \
  -F "file=@path/to/cvat_dataset.zip"

# 期望返回
{
  "task_id": "extract_xyz789",
  "message": "数据集导入成功，对象提取任务已启动"
}
```

### 4.6 WebSocket实时进度订阅（JavaScript）

```javascript
// 前端WebSocket连接示例
const ws = new WebSocket('ws://localhost:8080/api/v1/ws/task_abc123');

ws.onopen = () => {
  console.log('WebSocket连接已建立');
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('进度更新:', data);

  // 消息类型示例
  // 1. 进度推送
  if (data.type === 'progress') {
    console.log(`当前节点: ${data.progress.current_node}`);
    console.log(`进度: ${data.progress.percentage}%`);
  }

  // 2. 任务完成
  if (data.type === 'complete') {
    console.log('任务已完成！结果:', data.result_refs);
  }

  // 3. 任务失败
  if (data.type === 'error') {
    console.log('任务失败:', data.error);
  }
};

ws.onerror = (error) => {
  console.error('WebSocket错误:', error);
};

ws.onclose = () => {
  console.log('WebSocket连接已关闭');
};
```

---

## 五、前端界面使用

### 5.1 任务创建页面

**访问路径**: http://localhost:3000/task-create

**功能步骤**:
1. **选择模板**: 从下拉列表选择模板（smoking/smoke/repair_edge）
2. **选择背景图**: 从素材库选择背景图，或上传新背景
3. **选择对象**: 选择待插入的对象PNG（仅适用于对象插入类模板）
4. **配置参数**:
   - 审核阈值（默认0.8，低于阈值触发人工复核）
   - 放置策略（auto/manual）
5. **提交任务**: 点击"创建任务"按钮

### 5.2 任务详情页面

**访问路径**: http://localhost:3000/task-detail/{task_id}

**显示内容**:
- ✅ 任务基本信息（ID、模板、状态）
- ✅ 实时节点执行状态（WebSocket推送更新）
- ✅ 审核结果（score、issues、decision）
- ✅ 结果下载（最终合成图、YOLO标注、COCO标注）

**节点状态指示器**:
- 🔵 **Pending**: 等待执行
- 🟢 **Running**: 正在执行
- ✅ **Completed**: 已完成
- 🟡 **Skipped**: 已跳过（如FLUX节点在对象插入类模板中）
- 🔴 **Failed**: 执行失败（使用fallback降级）

### 5.3 人工复核队列页面

**访问路径**: http://localhost:3000/review-queue

**功能**:
- 显示所有审核评分低于阈值的任务
- 支持通过/拒绝操作
- 查看审核失败原因（issues列表）

### 5.4 素材库管理页面

**访问路径**: http://localhost:3000/asset-library

**功能**:
- **筛选**: 按类别（背景图、对象PNG）筛选
- **上传**: 上传新素材（背景图、对象PNG）
- **批量提取**: 从CVAT数据集批量提取对象PNG

---

## 六、测试执行

### 6.1 运行所有测试

```bash
cd backend

# 运行所有测试（148个）
python -m pytest -v

# 期望输出
================================== test session starts ==================================
...
tests/test_api/test_tasks.py::test_create_task PASSED
tests/test_backends/test_factory.py::test_factory_creates_local_backend PASSED
tests/test_plugins/test_anydoor.py::TestAnyDoorInsertPlugin::test_execute_success PASSED
...
================================== 148 passed in 46.07s ==================================
```

### 6.2 运行特定模块测试

#### API测试
```bash
python -m pytest tests/test_api/ -v

# 包含测试：
# - test_datasets.py (数据集导入测试)
# - test_tasks.py (任务创建/查询测试)
# - test_templates.py (模板查询测试)
# - test_websocket.py (WebSocket连接测试)
```

#### 插件测试
```bash
python -m pytest tests/test_plugins/ -v

# 包含测试（88个）：
# - test_anydoor.py (16个测试)
# - test_flux.py (15个测试)
# - test_qwen3vl.py (23个测试)
# - test_cvat_parser.py (10个测试)
# - test_sam2.py (7个测试)
# - test_lama.py (13个测试)
# - test_label.py (13个测试)
```

#### 后端与编排器测试
```bash
python -m pytest tests/test_backends/ tests/test_orchestrator/ -v

# 包含测试（10个）：
# - test_backends (6个测试)
# - test_orchestrator (4个测试)
```

### 6.3 测试覆盖率报告（可选）

```bash
# 安装pytest-cov
pip install pytest-cov

# 生成覆盖率报告
python -m pytest --cov=core --cov=api tests/

# 期望输出
---------- coverage: platform win32, python 3.11 ----------
Name                       Stmts   Miss  Cover
----------------------------------------------
core/backends/base.py         15      0   100%
core/plugins/base.py          20      0   100%
core/orchestrator/orchestrator.py  30      0   100%
...
----------------------------------------------
TOTAL                        200      0   100%
```

---

## 七、常见问题

### 7.1 服务启动问题

#### Q: API服务启动失败，提示"ModuleNotFoundError"
**A**: 确认Python依赖已安装
```bash
cd backend
pip install fastapi uvicorn pydantic pytest numpy pillow
```

#### Q: 前端服务启动失败，提示"Cannot find module"
**A**: 确认Node.js依赖已安装
```bash
cd web-ui
npm install
```

#### Q: WebSocket连接失败
**A**: 确认API服务已启动，端口8080未被占用
```bash
# 检查端口占用
netstat -ano | findstr :8080  # Windows
lsof -i :8080                 # Linux/Mac

# 如果端口占用，更换端口
uvicorn api.main:app --host 0.0.0.0 --port 8081 --reload
```

### 7.2 API接口问题

#### Q: 创建任务返回404
**A**: 确认API路径正确，检查路由注册
```bash
# 正确路径
curl -X POST http://localhost:8080/api/v1/tasks/ ...

# 错误路径（缺少/api/v1）
curl -X POST http://localhost:8080/tasks/ ...  # ❌ 错误
```

#### Q: WebSocket连接返回"Task not found"
**A**: 确认task_id存在，先通过API创建任务获取task_id
```bash
# 1. 先创建任务
curl -X POST http://localhost:8080/api/v1/tasks/ ...

# 2. 使用返回的task_id建立WebSocket连接
ws = new WebSocket('ws://localhost:8080/api/v1/ws/{task_id}');
```

### 7.3 测试问题

#### Q: pytest运行失败，提示"ImportError"
**A**: 确认PYTHONPATH设置正确
```bash
cd backend
set PYTHONPATH=%cd%      # Windows
export PYTHONPATH=$(pwd) # Linux/Mac

python -m pytest -v
```

#### Q: 插件测试失败
**A**: 检查插件依赖和模拟数据
- 确认所有插件测试使用Mock Backend（不依赖真实模型）
- 检查测试fixture是否正确设置

---

## 八、下一步操作

### 8.1 MVP验证完成后的下一步
1. ✅ **完成Docker部署验证**（启动docker-compose验证MinIO/Postgres/Redis）
2. ✅ **实现Celery Worker**（异步任务处理）
3. ✅ **集成真实MinIOStorage**（替换模拟存储）
4. ✅ **启动阶段二开发**（Task 14-20）

### 8.2 阶段二功能预览
| 功能 | 描述 | 预期效果 |
|-----|------|---------|
| **RemoteBackend** | 远程模型API调用 | 支持第三方模型服务 |
| **并行调度** | DAG节点并行执行 | 提升吞吐量 |
| **批量任务** | 批量创建100+任务 | 提升生产效率 |
| **监控告警** | Prometheus + Grafana | 生产环境运维能力 |
| **灰度发布** | 模板版本管理 | A/B测试能力 |

---

## 九、技术支持

### 文档资源
- **MVP交付报告**: `docs/mvp-delivery-report.md`
- **验收清单**: `.trae/specs/build-synthesis-platform/checklist.md`
- **任务清单**: `.trae/specs/build-synthesis-platform/tasks.md`
- **技术规格**: `.trae/specs/build-synthesis-platform/spec.md`

### API文档
- **Swagger UI**: http://localhost:8080/docs
- **ReDoc**: http://localhost:8080/redoc

---

**指南生成日期**: 2026-07-07
**适用版本**: MVP v1.0
**下次更新**: 阶段二启动时更新