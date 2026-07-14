# backend/api/routers/tasks.py
from fastapi import APIRouter, HTTPException, BackgroundTasks
from api.schemas.task import (
    TaskCreateRequest, TaskCreateResponse, TaskStatusResponse, TaskProgress,
    BatchTaskCreateRequest, BatchTaskCreateResponse, BatchTaskStatusResponse, BatchProgress,
    GrayscaleConfigResponse, GrayscaleStatsResponse, GrayscaleUpdateRequest,
    BatchTaskFromDatasetRequest
)
from api.models.task import TaskModel, TaskStatus, BatchTaskModel
from api.models.store_sqlite import task_store  # 改用SQLite存储
from core.utils.asset_selector import AssetSelector
from core.utils.storage import MinIOStorage
from core.orchestrator.grayscale_manager import GrayscaleManager
import asyncio
from datetime import datetime, timedelta
import uuid

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"])


@router.post("/", response_model=TaskCreateResponse)
async def create_task(request: TaskCreateRequest, background_tasks: BackgroundTasks):
    """创建任务（SubTask 11.1）"""
    # 创建任务模型
    task = TaskModel(
        template_name=request.template_name,
        background_ref=request.background_ref,
        object_refs=request.object_refs,
        config=request.config,
        status=TaskStatus.PENDING
    )

    # 存储任务
    await task_store.create_task(task)

    # 添加后台任务（使用FastAPI BackgroundTasks）
    background_tasks.add_task(execute_task_background, task.task_id)

    return TaskCreateResponse(task_id=task.task_id, status=task.status)


@router.get("/{task_id}/", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """查询任务状态（SubTask 11.2）"""
    task = await task_store.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    progress = TaskProgress(
        nodes_run=task.progress.get("nodes_run", []),
        current_node=task.progress.get("current_node"),
        percentage=task.progress.get("percentage")
    )

    return TaskStatusResponse(
        task_id=task.task_id,
        status=task.status,
        progress=progress,
        result_refs=task.result_refs,
        error=task.error,
        created_at=task.created_at,
        updated_at=task.updated_at
    )


async def execute_task_background(task_id: str):
    """后台执行任务（真实调用 Orchestrator）"""
    try:
        # 更新状态为 running
        await task_store.update_task_status(
            task_id,
            TaskStatus.RUNNING,
            progress={"nodes_run": [], "current_node": "init", "percentage": 0}
        )

        task = await task_store.get_task(task_id)
        if not task:
            return

        # 真实调用 Orchestrator（即使模型未加载，fallback机制会处理）
        from core.orchestrator.orchestrator import Orchestrator
        orchestrator = Orchestrator()

        # 创建 Context 并执行
        from core.orchestrator.context import Context
        context = Context(
            task_id=task_id,
            template=task.template_name,
            initial_data={
                "background": {"image_ref": task.background_ref},
                "object": {"png_refs": task.object_refs},
                "config": task.config
            }
        )

        # 执行工作流（真实代码路径，模型未加载时会fallback）
        result_context = await orchestrator.run_task(context)

        # 更新状态为 completed
        await task_store.update_task_status(
            task_id,
            TaskStatus.COMPLETED,
            progress={"nodes_run": result_context.data.get("lineage", {}).get("nodes_run", []), "current_node": None, "percentage": 100},
            result_refs=result_context.data.get("label", {})
        )

    except Exception as e:
        # 更新状态为 failed
        await task_store.update_task_status(
            task_id,
            TaskStatus.FAILED,
            error=str(e)
        )


@router.post("/preset/{preset_name}/", response_model=BatchTaskCreateResponse)
async def create_from_preset(preset_name: str, background_tasks: BackgroundTasks):
    """
    一键预设接口（简化配置）

    预设模板：
    - 变电站抽烟异常100张：smoking场景，100张，室内背景
    - 变电站玩手机异常50张：phone场景，50张，室内背景
    - 火灾烟雾异常200张：fire场景，200张，室内/室外背景
    """
    # 预设配置库
    presets = {
        "变电站抽烟异常100张": {
            "template_name": "smoking",
            "background_category": "backgrounds_indoor",
            "batch_size": 100,
            "object_selections": [{"category": "smoking_objects", "count": 1, "allow_duplicates": True}]
        },
        "变电站玩手机异常50张": {
            "template_name": "phone",
            "background_category": "backgrounds_indoor",
            "batch_size": 50,
            "object_selections": [{"category": "phone_objects", "count": 1, "allow_duplicates": True}]
        },
        "火灾烟雾异常200张": {
            "template_name": "fire",
            "background_category": "backgrounds_indoor",  # 或混合 indoor/outdoor
            "batch_size": 200,
            "object_selections": [{"category": "fire_objects", "count": 1, "allow_duplicates": True}]
        }
    }

    # 获取预设配置
    if preset_name not in presets:
        raise HTTPException(
            status_code=404,
            detail=f"Preset '{preset_name}' not found. Available: {list(presets.keys())}"
        )

    preset_config = presets[preset_name]

    # 创建批量任务请求
    request = BatchTaskCreateRequest(
        template_name=preset_config["template_name"],
        background_category=preset_config["background_category"],
        batch_size=preset_config["batch_size"],
        object_selections=preset_config["object_selections"],
        allow_duplicate_backgrounds=True,
        config={}
    )

    # 调用批量创建逻辑
    return await create_batch_tasks(request, background_tasks)


@router.post("/batch/", response_model=BatchTaskCreateResponse)
async def create_batch_tasks(request: BatchTaskCreateRequest, background_tasks: BackgroundTasks):
    """
    批量任务创建接口（Task 17.1）

    支持从素材库随机选取背景和对象，批量创建多个任务
    """
    # 初始化素材选择器（使用本地assets目录）
    storage = MinIOStorage(
        endpoint="localhost:9000",  # MVP虚拟MinIO
        access_key="minioadmin",
        secret_key="minioadmin"
    )
    selector = AssetSelector(storage, asset_library_path="assets")  # 使用本地assets目录

    # 1. 随机选取背景素材
    try:
        backgrounds = selector.random_select(
            request.background_category,
            request.batch_size,
            allow_duplicates=request.allow_duplicate_backgrounds
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # 2. 验证对象素材选择配置
    for selection in request.object_selections:
        if not selector.validate_selection(
            selection.category,
            selection.count,
            selection.allow_duplicates
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid object selection config for category '{selection.category}'"
            )

    # 3. 创建批量任务模型
    batch = BatchTaskModel(
        template_name=request.template_name,
        total_tasks=request.batch_size,
        status="pending"
    )

    # 4. 批量创建所有任务（单次INSERT替代N次）
    tasks_to_create = []
    task_ids = []
    for i, background_ref in enumerate(backgrounds):
        # 随机选取对象素材
        object_selections_dict = selector.random_select_batch(
            [sel.model_dump() for sel in request.object_selections]
        )

        # 合并所有对象引用
        object_refs = []
        for category, refs in object_selections_dict.items():
            object_refs.extend(refs)

        # 创建任务对象（先不插入数据库）
        task = TaskModel(
            template_name=request.template_name,
            background_ref=background_ref,
            object_refs=object_refs,
            config=request.config,
            status=TaskStatus.PENDING,
            progress={"batch_id": batch.batch_id, "batch_index": i}
        )

        tasks_to_create.append(task)
        task_ids.append(task.task_id)

    # 单次批量INSERT（替代N次逐条INSERT）
    await task_store.create_batch_tasks_bulk(tasks_to_create)

    # 添加后台执行任务
    for task_id in task_ids:
        background_tasks.add_task(execute_task_background, task_id)

    # 5. 更新批量任务信息
    batch.task_ids = task_ids
    await task_store.create_batch_task(batch)

    return BatchTaskCreateResponse(
        batch_id=batch.batch_id,
        task_ids=task_ids,
        total_tasks=len(task_ids),
        status=batch.status
    )


@router.get("/batch/{batch_id}/", response_model=BatchTaskStatusResponse)
async def get_batch_task_status(batch_id: str):
    """
    批量任务进度聚合查询（Task 17.3）

    返回批量任务的聚合进度信息
    """
    batch = await task_store.get_batch_task(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch task not found")

    # 获取聚合进度
    progress_dict = await task_store.get_batch_progress(batch_id)

    # 构建响应
    progress = BatchProgress(
        total_tasks=progress_dict.get("total_tasks", 0),
        completed=progress_dict.get("completed", 0),
        failed=progress_dict.get("failed", 0),
        running=progress_dict.get("running", 0),
        pending=progress_dict.get("pending", 0),
        success_rate=progress_dict.get("success_rate"),
        avg_duration_seconds=progress_dict.get("avg_duration_seconds")
    )

    # 计算预计完成时间（简单估算）
    estimated_completion = None
    if progress.running > 0 and progress.avg_duration_seconds:
        remaining_tasks = progress.pending + progress.running
        estimated_seconds = remaining_tasks * progress.avg_duration_seconds
        estimated_completion = datetime.utcnow() + timedelta(seconds=estimated_seconds)

    return BatchTaskStatusResponse(
        batch_id=batch.batch_id,
        template_name=batch.template_name,
        progress=progress,
        task_ids=batch.task_ids,
        created_at=batch.created_at,
        estimated_completion=estimated_completion
    )


# 灰度发布API（Task 19）
@router.get("/grayscale/{template_name}/config/", response_model=GrayscaleConfigResponse)
async def get_grayscale_config(template_name: str):
    """获取模板的灰度配置（Task 19.2）"""
    grayscale_manager = GrayscaleManager()

    template_config = grayscale_manager.config['grayscale_config']['templates'].get(template_name)
    if not template_config:
        raise HTTPException(status_code=404, detail=f"Template {template_name} not configured for grayscale")

    return GrayscaleConfigResponse(
        template_name=template_name,
        stable_version=template_config['stable_version'],
        grayscale_version=template_config['grayscale_version'],
        percentage=template_config['percentage'],
        enabled=grayscale_manager.is_enabled()
    )


@router.get("/grayscale/{template_name}/stats/", response_model=GrayscaleStatsResponse)
async def get_grayscale_stats(template_name: str):
    """获取灰度版本统计对比（Task 19.3）"""
    grayscale_manager = GrayscaleManager()

    try:
        stats = grayscale_manager.compare_version_stats(template_name)

        return GrayscaleStatsResponse(
            template_name=stats['template_name'],
            v1_stats=stats['v1_stats'],
            v2_stats=stats['v2_stats'],
            differences=stats['differences'],
            recommendation=stats['recommendation']
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/grayscale/update/", response_model=GrayscaleConfigResponse)
async def update_grayscale_percentage(request: GrayscaleUpdateRequest):
    """更新灰度流量百分比"""
    grayscale_manager = GrayscaleManager()

    try:
        grayscale_manager.update_grayscale_percentage(request.template_name, request.percentage)

        template_config = grayscale_manager.config['grayscale_config']['templates'].get(request.template_name)

        return GrayscaleConfigResponse(
            template_name=request.template_name,
            stable_version=template_config['stable_version'],
            grayscale_version=template_config['grayscale_version'],
            percentage=request.percentage,
            enabled=grayscale_manager.is_enabled()
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/batch/from-dataset/{dataset_id}/", response_model=BatchTaskCreateResponse)
async def create_batch_from_dataset(
    dataset_id: str,
    request: BatchTaskFromDatasetRequest,
    background_tasks: BackgroundTasks
):
    """从数据集创建批量任务"""
    # 获取数据集元数据
    dataset = await task_store.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    # 解析CVAT标注数据（从import_path）
    from core.utils.cvat_parser import parse_cvat_annotations
    import os
    annotations_path = os.path.join(dataset.import_path, "annotations.xml")
    with open(annotations_path, 'r', encoding='utf-8') as f:
        xml_content = f.read()
    images = parse_cvat_annotations(xml_content)

    # 创建批量任务
    tasks_to_create = []
    task_ids = []

    for image_id, cvat_image in images.items():
        if not cvat_image.has_annotations():
            continue

        # 提取背景图路径
        background_ref = f"file://{os.path.join(dataset.import_path, 'images', cvat_image.name)}"

        # 提取标注对象（多标签支持）
        object_refs = []
        for annotation in cvat_image.annotations:
            # 根据标签映射到素材分类
            template_map = {
                "smoking": "smoking_objects",
                "smoke": "fire_objects",
                "phone": "phone_objects"
            }
            category = template_map.get(annotation.label, "unknown_objects")
            object_refs.append(f"cvat://{dataset_id}/{image_id}/{annotation.label}")

        # 创建任务（使用第一个标注的标签作为模板名称）
        first_label = cvat_image.annotations[0].label
        task = TaskModel(
            template_name=request.template_name or first_label,
            background_ref=background_ref,
            object_refs=object_refs,
            config=request.config,
            status=TaskStatus.PENDING,
            progress={"dataset_id": dataset_id, "image_id": image_id}
        )
        tasks_to_create.append(task)
        task_ids.append(task.task_id)

    # 批量INSERT
    await task_store.create_batch_tasks_bulk(tasks_to_create)

    # 后台执行
    for task_id in task_ids:
        background_tasks.add_task(execute_task_background, task_id)

    return BatchTaskCreateResponse(
        batch_id=str(uuid.uuid4()),
        task_ids=task_ids,
        total_tasks=len(task_ids),
        status="pending"
    )