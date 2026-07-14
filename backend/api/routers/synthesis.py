# backend/api/routers/synthesis.py
"""合成数据集平台 API 路由（Task 14-15）

暴露项目管理、CVAT 导入、素材管理、批量作业、人工审核、数据集导出
等 REST 接口。所有路由前缀为 /api/v1/synthesis。
"""
import dataclasses
import hashlib
import os
import tempfile
import threading

import cv2
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from typing import Optional, List

from core.config import settings
from core.logging_config import get_logger
from core.project.manager import ProjectManager
from core.project.models import ClassSchema
from core.asset_library.defect_store import DefectStore
from core.asset_library.background_store import BackgroundStore
from core.asset_library.importer import CVATImporter
from core.batch_job.manager import BatchJobManager
from core.batch_job.models import SynthesisConfig
from core.review.manual_queue import ManualReviewQueue

logger = get_logger("api.routers.synthesis")

router = APIRouter(prefix="/api/v1/synthesis", tags=["synthesis"])

# 全局作业运行状态跟踪
_running_jobs: dict[str, bool] = {}
_job_lock = threading.Lock()

# 预览端点允许访问的根目录白名单（运行时初始化）
_ALLOWED_PREVIEW_ROOTS: list[str] = []


def _init_allowed_roots():
    """初始化预览允许访问的根目录白名单（realpath 规范化）。

    白名单包括：
    - 配置中定义的数据目录（DATA_DIR, UPLOAD_DIR 等）
    - 项目根目录（基于本文件位置推导，避免依赖运行目录）
    - DATA_DIR 的父目录（覆盖用户放在 data 同级目录的数据集）
    - DB_PATH 所在目录

    这样设计是因为：用户选择在后端目录运行服务，即表示信任该目录及其子目录。
    本地导入的 CVAT 数据集目录通常位于项目根目录下，需要被预览端点访问。
    """
    global _ALLOWED_PREVIEW_ROOTS
    if _ALLOWED_PREVIEW_ROOTS:
        return
    candidates = [
        settings.DATA_DIR,
        settings.UPLOAD_DIR,
        settings.SYNTHESIS_OUTPUT_DIR,
        settings.EXTRACTED_DEFECTS_DIR,
        settings.CVAT_IMPORTS_DIR,
        settings.EXPORT_DIR,
        os.path.dirname(settings.DB_PATH) or ".",
    ]
    # 基于当前文件位置推导项目根目录：backend/api/routers -> 项目根目录
    # 避免依赖运行目录 os.path.realpath(".")，提升跨目录部署稳定性
    try:
        project_root = os.path.realpath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..")
        )
    except (OSError, ValueError):
        project_root = ""
    if project_root:
        candidates.append(project_root)

    # 添加 DATA_DIR 的父目录，覆盖用户放在 data 同级目录的数据集
    data_dir_parent = os.path.dirname(settings.DATA_DIR)
    if data_dir_parent:
        candidates.append(data_dir_parent)

    roots = []
    for c in candidates:
        if c:
            try:
                roots.append(os.path.realpath(c))
            except (OSError, ValueError):
                continue
    # 去重
    _ALLOWED_PREVIEW_ROOTS = list(dict.fromkeys(roots))


def _is_path_allowed(file_path: str) -> bool:
    """校验文件路径是否在白名单根目录下，防止路径穿越。"""
    _init_allowed_roots()
    try:
        real = os.path.realpath(file_path)
    except (OSError, ValueError):
        logger.warning("预览路径解析失败: %s", file_path)
        return False
    for root in _ALLOWED_PREVIEW_ROOTS:
        if real == root or real.startswith(root + os.sep):
            return True
    logger.warning(
        "预览路径不在白名单内: %s; 白名单根目录: %s",
        real,
        _ALLOWED_PREVIEW_ROOTS[:5],
    )
    return False


def _add_allowed_root(path: str) -> None:
    """动态添加一个允许预览访问的根目录（用于本地目录导入）。

    导入本地 CVAT 数据集目录后，该目录下的图片需要通过预览端点访问，
    因此需要动态加入白名单。使用 realpath 规范化并去重。
    """
    _init_allowed_roots()
    if not path:
        return
    real = os.path.realpath(path)
    if real not in _ALLOWED_PREVIEW_ROOTS:
        _ALLOWED_PREVIEW_ROOTS.append(real)
        logger.info("Added allowed preview root: %s", real)


def _thumbnail_cache_path(file_path: str, max_size: int) -> str:
    """根据源文件路径 + 目标尺寸生成缩略图缓存路径。"""
    key = f"{os.path.realpath(file_path)}:{max_size}"
    h = hashlib.md5(key.encode("utf-8")).hexdigest()
    return os.path.join(settings.THUMBNAIL_DIR, f"{h}.webp")


def _generate_thumbnail(file_path: str, max_size: int = 240) -> Optional[str]:
    """生成缩略图并缓存到 THUMBNAIL_DIR，返回缓存路径。

    使用 WebP 编码（体积小、质量好），按比例缩放到 max_size 内。
    若源图小于 max_size，则不放大。
    """
    cache_path = _thumbnail_cache_path(file_path, max_size)
    if os.path.exists(cache_path):
        return cache_path

    img = cv2.imread(file_path, cv2.IMREAD_COLOR)
    if img is None:
        file_exists = os.path.exists(file_path)
        file_size = os.path.getsize(file_path) if file_exists else -1
        logger.warning(
            "缩略图生成失败，无法读取源图: %s (exists=%s, size=%s, ext=%s)",
            file_path,
            file_exists,
            file_size,
            os.path.splitext(file_path)[1].lower(),
        )
        return None

    h, w = img.shape[:2]
    if max(h, w) > max_size:
        scale = max_size / max(h, w)
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    ok = cv2.imwrite(cache_path, img, [cv2.IMWRITE_WEBP_QUALITY, 80])
    if not ok:
        logger.warning("缩略图缓存写入失败: %s", cache_path)
        return None
    return cache_path


# ----------------------------------------------------------------------
# 请求模型
# ----------------------------------------------------------------------
class ClassSchemaItem(BaseModel):
    """类别定义"""
    class_name: str = Field(..., description="类别名称")
    annotation_type: str = Field(..., description="标注类型 (box/polygon/obb/keypoints)")
    color: str = Field(..., description="类别颜色，如 #FF0000")
    allowed_regions: Optional[List[str]] = Field(
        default=None,
        description="允许放置的ADE20K语义区域列表（组名如ground_outdoor或类别名如table），None表示不约束"
    )


class CreateProjectRequest(BaseModel):
    """创建项目请求"""
    name: str = Field(..., description="项目名称")
    class_schema: List[ClassSchemaItem] = Field(..., description="类别定义列表")


class UpdateStatusRequest(BaseModel):
    """更新项目状态请求"""
    status: str = Field(..., description="项目状态 (active/archived)")


class SynthesisConfigBody(BaseModel):
    """合成配置请求体"""
    target_count: int = Field(default=100, description="目标合成数量")
    multi_defect: bool = Field(default=False, description="是否允许多缺陷单图")
    max_defects_per_image: int = Field(default=1, description="每张图最多缺陷数")
    aug_preset: str = Field(default="random", description="增强预设")
    enable_review: bool = Field(default=False, description="是否启用审核")
    enable_auto_filter: bool = Field(default=False, description="是否启用大模型初筛")
    export_formats: List[str] = Field(default_factory=lambda: ["yolo"], description="导出格式列表")
    blend_mode: Optional[str] = Field(
        default=None,
        description='融合模式: "alpha"（默认,简单 alpha 混合）或 "seamless"（色调匹配+泊松融合,缓解贴图感）。None 表示使用默认 alpha。仅 compose_mode="fast" 时生效'
    )
    compose_mode: Optional[str] = Field(
        default=None,
        description='合成模式: "fast"（默认,使用 blend_mode）或 "quality"（AnyDoor 重绘,光照/色调一致性最佳,需 GPU）。None 表示使用默认 fast。quality 模式下 blend_mode 被忽略;AnyDoor 不可用时 fallback 到 seamless'
    )


class CreateJobRequest(BaseModel):
    """创建批量作业请求"""
    project_id: str = Field(..., description="项目ID")
    config: SynthesisConfigBody = Field(..., description="合成配置")


class ReviewActionRequest(BaseModel):
    """审核操作请求"""
    reviewer: Optional[str] = Field(default=None, description="审核员标识")
    comment: Optional[str] = Field(default=None, description="审核备注")


class ExportRequest(BaseModel):
    """数据集导出请求"""
    project_id: str = Field(..., description="项目ID")
    job_id: str = Field(..., description="作业ID")
    formats: List[str] = Field(default_factory=lambda: ["yolo"], description="导出格式列表")
    split_config: Optional[dict] = Field(default=None, description="划分配置")
    version_tag: Optional[str] = Field(default=None, description="版本标签")


# ----------------------------------------------------------------------
# 辅助函数
# ----------------------------------------------------------------------
def _as_dict(obj) -> dict:
    """将 dataclass 对象转换为 dict（递归转换嵌套 dataclass）。"""
    return dataclasses.asdict(obj)


def _output_base() -> str:
    """根据 DB_PATH 推导输出根目录，保证测试时输出落到临时目录。"""
    parent = os.path.dirname(settings.DB_PATH)
    return os.path.join(parent, "exports") if parent else "exports"


def _synthesis_output_dir() -> str:
    """根据 DB_PATH 推导合成结果输出目录。"""
    parent = os.path.dirname(settings.DB_PATH)
    return os.path.join(parent, "synthesis_output") if parent else "synthesis_output"


def _handle_not_found(entity: str, entity_id: str):
    raise HTTPException(status_code=404, detail=f"{entity}不存在: {entity_id}")


def _handle_bad_request(message: str):
    raise HTTPException(status_code=400, detail=message)


# ======================================================================
# 图片预览与缩略图路由
# ======================================================================
@router.get("/preview")
async def preview_file(path: str = Query(..., description="文件绝对路径")):
    """预览原始文件（FileResponse，带安全路径校验）。

    仅允许访问白名单根目录下的文件，防止路径穿越攻击。
    """
    if not path:
        logger.warning("预览请求缺少 path 参数")
        raise HTTPException(status_code=400, detail="path 参数必填")
    if not _is_path_allowed(path):
        logger.warning("预览文件被拒绝访问: %s", path)
        _init_allowed_roots()
        raise HTTPException(
            status_code=403,
            detail={
                "message": "路径不在允许的访问范围内",
                "requested_path": path,
                "allowed_roots": _ALLOWED_PREVIEW_ROOTS[:10],
            },
        )
    if not os.path.isfile(path):
        logger.warning("预览文件不存在: %s", path)
        raise HTTPException(status_code=404, detail="文件不存在")

    # 根据扩展名决定 media_type
    ext = os.path.splitext(path)[1].lower()
    media_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".bmp": "image/bmp",
    }
    media_type = media_map.get(ext, "application/octet-stream")
    return FileResponse(path, media_type=media_type, headers={
        "Cache-Control": "public, max-age=3600",
    })


@router.get("/preview/thumbnail")
async def preview_thumbnail(
    path: str = Query(..., description="文件绝对路径"),
    size: int = Query(240, ge=32, le=1024, description="缩略图最大边长"),
):
    """生成并返回缩略图（服务端生成，缓存到磁盘）。

    首次请求时生成缩略图并缓存，后续请求直接返回缓存文件。
    使用 WebP 编码，体积小、质量好。
    """
    if not path:
        logger.warning("缩略图请求缺少 path 参数")
        raise HTTPException(status_code=400, detail="path 参数必填")
    if not _is_path_allowed(path):
        logger.warning("缩略图文件被拒绝访问: %s", path)
        _init_allowed_roots()
        raise HTTPException(
            status_code=403,
            detail={
                "message": "路径不在允许的访问范围内",
                "requested_path": path,
                "allowed_roots": _ALLOWED_PREVIEW_ROOTS[:10],
            },
        )
    if not os.path.isfile(path):
        logger.warning("缩略图源文件不存在: %s", path)
        raise HTTPException(status_code=404, detail="文件不存在")

    cache_path = _generate_thumbnail(path, max_size=size)
    if not cache_path or not os.path.isfile(cache_path):
        # 缩略图生成失败，回退到原始文件
        logger.warning("缩略图生成失败，回退到原图: %s", path)
        ext = os.path.splitext(path)[1].lower()
        media_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".bmp": "image/bmp",
        }
        media_type = media_map.get(ext, "image/jpeg")
        return FileResponse(path, media_type=media_type, headers={
            "Cache-Control": "public, max-age=3600",
        })

    return FileResponse(cache_path, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=86400",
    })


# ======================================================================
# 项目管理路由
# ======================================================================
@router.post("/projects/")
async def create_project(request: CreateProjectRequest):
    """创建项目"""
    pm = ProjectManager(settings.DB_PATH)
    class_schema = [
        ClassSchema(
            class_name=item.class_name,
            annotation_type=item.annotation_type,
            color=item.color,
            allowed_regions=item.allowed_regions,
        )
        for item in request.class_schema
    ]
    project = pm.create_project(name=request.name, class_schema=class_schema)
    return _as_dict(project)


@router.get("/projects/")
async def list_projects(status: Optional[str] = None):
    """列出项目（可按 status 过滤）"""
    pm = ProjectManager(settings.DB_PATH)
    projects = pm.list_projects(status=status)
    return [_as_dict(p) for p in projects]


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    """获取项目详情"""
    pm = ProjectManager(settings.DB_PATH)
    project = pm.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return _as_dict(project)


@router.patch("/projects/{project_id}/status")
async def update_project_status(project_id: str, request: UpdateStatusRequest):
    """更新项目状态"""
    pm = ProjectManager(settings.DB_PATH)
    # 先检查项目是否存在
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    success = pm.update_project_status(project_id, request.status)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to update project status")
    return {"project_id": project_id, "status": request.status}


@router.delete("/projects/{project_id}")
async def delete_project(project_id: str):
    """删除项目"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    success = pm.delete_project(project_id)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to delete project")
    return {"project_id": project_id, "deleted": True}


# ======================================================================
# CVAT 导入路由
# ======================================================================
@router.post("/projects/{project_id}/import-cvat")
async def import_cvat(project_id: str, file: UploadFile = File(...)):
    """导入 CVAT zip 包"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    if not (file.filename or "").endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only ZIP files are supported")

    # 保存上传文件到临时文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        importer = CVATImporter(settings.DB_PATH)
        result = importer.import_zip(tmp_path, project_id)
        # ZIP 导入解压后的图片通过绝对路径被预览，需要加入白名单
        extract_dir = result.get("extract_dir") if isinstance(result, dict) else None
        if extract_dir and os.path.isdir(extract_dir):
            _add_allowed_root(extract_dir)
            images_dir = os.path.join(extract_dir, "images")
            if os.path.isdir(images_dir):
                _add_allowed_root(images_dir)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Import failed: {e}")
    finally:
        # 清理临时zip文件
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


class ImportLocalDatasetRequest(BaseModel):
    """本地目录导入请求"""
    dataset_dir: str = Field(..., description="数据集根目录（包含 annotations.xml）")


@router.post("/projects/{project_id}/import-local-dataset")
async def import_local_dataset(
    project_id: str,
    request: ImportLocalDatasetRequest,
):
    """导入本地 CVAT 格式目录（支持合并数据集场景）。

    适用于服务器上已存在的 CVAT 数据集目录（包含 annotations.xml
    和 images/ 子目录）。每次导入都会追加到项目的素材库，不会清空
    已有数据，因此支持同一项目持续新增多个数据集。
    """
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    dataset_dir = os.path.abspath(request.dataset_dir)
    if not os.path.isdir(dataset_dir):
        raise HTTPException(status_code=400, detail=f"目录不存在: {dataset_dir}")

    try:
        importer = CVATImporter(settings.DB_PATH)
        result = importer.import_directory(dataset_dir, project_id)
        # 导入成功后，将该数据集目录加入预览白名单，
        # 以便前端能访问原始背景图（image_path 存的是绝对路径）
        _add_allowed_root(dataset_dir)
        # 同时把常见的图片子目录也加入白名单，避免相对路径解析不一致导致访问失败
        images_dir = os.path.join(dataset_dir, "images")
        if os.path.isdir(images_dir):
            _add_allowed_root(images_dir)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Import failed: {e}")


# ======================================================================
# 素材管理路由
# ======================================================================
@router.post("/projects/{project_id}/backgrounds/upload")
async def upload_background(project_id: str, file: UploadFile = File(...)):
    """上传背景图"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    # 保存文件到 data/backgrounds/{project_id}/{filename}
    parent = os.path.dirname(settings.DB_PATH)
    bg_dir = os.path.join(parent, "backgrounds", project_id) if parent else os.path.join("backgrounds", project_id)
    os.makedirs(bg_dir, exist_ok=True)
    filename = file.filename or "background.png"
    save_path = os.path.join(bg_dir, filename)
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    bs = BackgroundStore(settings.DB_PATH)
    bg = bs.add(
        project_id=project_id,
        image_path=save_path,
        source="manual_upload",
    )
    return _as_dict(bg)


@router.get("/projects/{project_id}/defects")
async def list_defects(
    project_id: str,
    class_name: Optional[str] = None,
    page: int = Query(1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(50, ge=1, le=500, description="每页数量"),
    paginated: bool = Query(False, description="是否使用分页模式"),
):
    """列出缺陷样本（可按 class_name 过滤，支持分页）。

    paginated=true 时返回分页结构：
        {items, total, page, page_size, total_pages}
    paginated=false（默认）时返回数组（向后兼容）。
    """
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    ds = DefectStore(settings.DB_PATH)
    if paginated:
        result = ds.list_paginated(
            project_id=project_id,
            page=page,
            page_size=page_size,
            class_name=class_name,
        )
        return {
            "items": [_as_dict(d) for d in result["items"]],
            "total": result["total"],
            "page": result["page"],
            "page_size": result["page_size"],
            "total_pages": result["total_pages"],
        }
    # 非分页模式（向后兼容）
    if class_name:
        defects = ds.list_by_class(project_id, class_name)
    else:
        defects = ds.list_all(project_id)
    return [_as_dict(d) for d in defects]


@router.get("/projects/{project_id}/backgrounds")
async def list_backgrounds(
    project_id: str,
    page: int = Query(1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(50, ge=1, le=500, description="每页数量"),
    paginated: bool = Query(False, description="是否使用分页模式"),
):
    """列出背景图（支持分页）。

    paginated=true 时返回分页结构：
        {items, total, page, page_size, total_pages}
    paginated=false（默认）时返回数组（向后兼容）。
    """
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    bs = BackgroundStore(settings.DB_PATH)
    if paginated:
        result = bs.list_paginated(
            project_id=project_id,
            page=page,
            page_size=page_size,
        )
        return {
            "items": [_as_dict(b) for b in result["items"]],
            "total": result["total"],
            "page": result["page"],
            "page_size": result["page_size"],
            "total_pages": result["total_pages"],
        }
    backgrounds = bs.list_all(project_id)
    return [_as_dict(b) for b in backgrounds]


@router.get("/projects/{project_id}/stats")
async def get_stats(project_id: str):
    """统计信息（缺陷数、背景数、作业数等）"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    ds = DefectStore(settings.DB_PATH)
    bs = BackgroundStore(settings.DB_PATH)
    jm = BatchJobManager(settings.DB_PATH)

    defect_count = ds.count(project_id)
    background_count = bs.count(project_id)
    jobs = jm.list_jobs(project_id)

    # 按类别统计缺陷数
    project = pm.get_project(project_id)
    defects_by_class = {}
    if project:
        for cs in project.class_schema:
            defects_by_class[cs.class_name] = ds.count(project_id, cs.class_name)

    return {
        "project_id": project_id,
        "defect_count": defect_count,
        "background_count": background_count,
        "job_count": len(jobs),
        "defects_by_class": defects_by_class,
    }


# ======================================================================
# 批量作业路由
# ======================================================================
@router.post("/jobs/")
async def create_job(request: CreateJobRequest):
    """创建批量作业"""
    pm = ProjectManager(settings.DB_PATH)
    project = pm.get_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # 从项目 class_schema 提取 per-class allowed_regions（用于语义区域约束）
    # 只有配置了 allowed_regions 的类别才会进入映射，未配置的类别不约束
    class_allowed_regions: dict = {}
    for cs in project.class_schema:
        if cs.allowed_regions:
            class_allowed_regions[cs.class_name] = cs.allowed_regions
    class_allowed_regions = class_allowed_regions or None

    # 从请求体构造 SynthesisConfig
    config = SynthesisConfig(
        target_count=request.config.target_count,
        multi_defect=request.config.multi_defect,
        max_defects_per_image=request.config.max_defects_per_image,
        aug_preset=request.config.aug_preset,
        enable_review=request.config.enable_review,
        enable_auto_filter=request.config.enable_auto_filter,
        export_formats=list(request.config.export_formats),
        class_allowed_regions=class_allowed_regions,
        blend_mode=request.config.blend_mode,
        compose_mode=request.config.compose_mode,
    )

    # 从数据库收集背景图与缺陷池
    bs = BackgroundStore(settings.DB_PATH)
    backgrounds = bs.list_all(request.project_id)
    background_ids = [b.bg_id for b in backgrounds]

    ds = DefectStore(settings.DB_PATH)
    defects = ds.list_all(request.project_id)
    defect_pool: dict = {}
    for d in defects:
        defect_pool.setdefault(d.class_name, []).append(d.defect_id)

    jm = BatchJobManager(settings.DB_PATH)
    try:
        job = jm.create_job(
            project_id=request.project_id,
            config=config,
            background_ids=background_ids,
            defect_pool=defect_pool,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _as_dict(job)


@router.get("/jobs/")
async def list_jobs(project_id: Optional[str] = None):
    """列出作业（可按 project_id 过滤）"""
    jm = BatchJobManager(settings.DB_PATH)
    jobs = jm.list_jobs(project_id)
    return [_as_dict(j) for j in jobs]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    """获取作业详情"""
    jm = BatchJobManager(settings.DB_PATH)
    job = jm.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _as_dict(job)


@router.get("/jobs/{job_id}/progress")
async def get_job_progress(job_id: str):
    """获取作业进度"""
    jm = BatchJobManager(settings.DB_PATH)
    progress = jm.get_progress(job_id)
    if progress is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return progress


@router.get("/jobs/{job_id}/tasks")
async def list_subtasks(
    job_id: str,
    status: Optional[str] = None,
    page: int = Query(1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(50, ge=1, le=500, description="每页数量"),
    paginated: bool = Query(False, description="是否使用分页模式"),
):
    """列出子任务（可按 status 过滤，支持分页）。

    paginated=true 时返回分页结构：
        {items, total, page, page_size, total_pages}
    paginated=false（默认）时返回数组（向后兼容）。
    """
    jm = BatchJobManager(settings.DB_PATH)
    if not jm.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    if paginated:
        result = jm.list_subtasks_paginated(
            job_id=job_id,
            status=status,
            page=page,
            page_size=page_size,
        )
        return {
            "items": [_as_dict(s) for s in result["items"]],
            "total": result["total"],
            "page": result["page"],
            "page_size": result["page_size"],
            "total_pages": result["total_pages"],
        }
    subtasks = jm.list_subtasks(job_id, status=status)
    return [_as_dict(s) for s in subtasks]


@router.post("/jobs/{job_id}/pause")
async def pause_job(job_id: str):
    """暂停作业"""
    jm = BatchJobManager(settings.DB_PATH)
    if not jm.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    success = jm.pause_job(job_id)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to pause job")
    return {"job_id": job_id, "status": "paused"}


@router.post("/jobs/{job_id}/resume")
async def resume_job(job_id: str):
    """恢复作业"""
    jm = BatchJobManager(settings.DB_PATH)
    if not jm.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    success = jm.resume_job(job_id)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to resume job")
    return {"job_id": job_id, "status": "running"}


@router.post("/jobs/{job_id}/run")
async def run_job(job_id: str, background_tasks: BackgroundTasks):
    """异步运行作业"""
    jm = BatchJobManager(settings.DB_PATH)
    job = jm.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="作业不存在")

    with _job_lock:
        if _running_jobs.get(job_id):
            raise HTTPException(status_code=409, detail="作业正在运行中")
        _running_jobs[job_id] = True

    # 恢复作业状态
    jm.resume_job(job_id)

    # 延迟导入 BatchWorker（依赖 cv2/numpy）
    from core.batch_job.worker import BatchWorker

    # 异步执行
    def _run_in_thread():
        try:
            worker = BatchWorker(settings.DB_PATH, settings.SYNTHESIS_OUTPUT_DIR)
            config = job.config
            result = worker.run_job(job_id, config)
            logger.info(f"Job {job_id} completed: {result}")
        except Exception as e:
            logger.error(f"Job {job_id} failed: {e}", exc_info=True)
            jm.update_subtask_status_for_failed_job(job_id, str(e))
        finally:
            with _job_lock:
                _running_jobs[job_id] = False

    background_tasks.add_task(_run_in_thread)

    return {"message": "作业已启动", "job_id": job_id, "status": "running"}


@router.get("/jobs/{job_id}/run-status")
async def get_run_status(job_id: str):
    """查询作业运行状态"""
    with _job_lock:
        is_running = _running_jobs.get(job_id, False)
    return {"job_id": job_id, "is_running": is_running}


# ======================================================================
# 审核路由
# ======================================================================
@router.get("/jobs/{job_id}/review/pending")
async def list_pending_review(job_id: str):
    """列出待审核项"""
    jm = BatchJobManager(settings.DB_PATH)
    if not jm.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    rq = ManualReviewQueue(settings.DB_PATH)
    items = rq.list_pending(job_id=job_id)
    return [_as_dict(i) for i in items]


@router.post("/review/{item_id}/approve")
async def approve_review(item_id: str, request: ReviewActionRequest):
    """通过审核"""
    rq = ManualReviewQueue(settings.DB_PATH)
    if not rq.get(item_id):
        raise HTTPException(status_code=404, detail="Review item not found")
    success = rq.approve(item_id, reviewer=request.reviewer, comment=request.comment)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to approve review item")
    return {"item_id": item_id, "status": "approved"}


@router.post("/review/{item_id}/reject")
async def reject_review(item_id: str, request: ReviewActionRequest):
    """拒绝审核"""
    rq = ManualReviewQueue(settings.DB_PATH)
    if not rq.get(item_id):
        raise HTTPException(status_code=404, detail="Review item not found")
    success = rq.reject(item_id, reviewer=request.reviewer, comment=request.comment)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to reject review item")
    return {"item_id": item_id, "status": "rejected"}


# ======================================================================
# 导出路由
# ======================================================================
@router.post("/export/")
async def export_dataset(request: ExportRequest):
    """导出数据集"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(request.project_id):
        raise HTTPException(status_code=404, detail="Project not found")

    jm = BatchJobManager(settings.DB_PATH)
    job = jm.get_job(request.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # 从已完成的子任务构建导出 items
    subtasks = jm.list_subtasks(request.job_id, status="completed")
    items = []
    for st in subtasks:
        items.append({
            "image_path": st.result_path,
            "annotations": st.annotations or [],
        })

    if not items:
        raise HTTPException(status_code=400, detail="No completed subtasks to export")

    # 延迟导入 DatasetExporter
    from core.dataset_export.exporter import DatasetExporter

    exporter = DatasetExporter()
    result = exporter.export(
        project_id=request.project_id,
        job_id=request.job_id,
        items=items,
        formats=request.formats,
        split_config=request.split_config,
        version_tag=request.version_tag,
        output_base=_output_base(),
    )

    # 创建数据集版本记录
    pm.create_version(
        project_id=request.project_id,
        version_tag=result["version_tag"],
        job_id=request.job_id,
        total_images=result["total_images"],
        split_config=request.split_config,
        export_formats=request.formats,
        file_path=result["output_dir"],
    )

    return result


@router.get("/projects/{project_id}/versions")
async def list_versions(project_id: str):
    """列出数据集版本"""
    pm = ProjectManager(settings.DB_PATH)
    if not pm.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    versions = pm.list_versions(project_id)
    return [_as_dict(v) for v in versions]
