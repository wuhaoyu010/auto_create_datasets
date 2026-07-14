# backend/api/routers/datasets.py
from fastapi import APIRouter, UploadFile, File, HTTPException
from api.schemas.dataset import (
    DatasetImportResponse,
    ImportStatusResponse,
    DatasetListResponse,
    DatasetDetailResponse,
    DatasetSchema,
)
from api.models.dataset import DatasetModel
from api.models.store_sqlite import task_store
import asyncio
import zipfile
import tempfile
import os

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


def _dataset_to_schema(dataset: DatasetModel) -> DatasetSchema:
    """将 DatasetModel 转换为响应schema"""
    return DatasetSchema.model_validate(dataset.model_dump())


@router.post("/import/", response_model=DatasetImportResponse)
async def import_dataset(file: UploadFile = File(...)):
    """导入CVAT数据集（SubTask 11.3）

    在请求上下文中读取文件内容后启动后台解析任务。
    不能将 UploadFile 直接传给后台任务——请求结束后 FastAPI 会关闭
    UploadFile 的底层文件流，导致后台任务读取到空数据而失败。
    """
    # 验证文件类型
    if not file.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only ZIP files are supported")

    # 在请求上下文中读取完整文件内容
    content = await file.read()
    filename = file.filename

    # 创建导入记录
    from api.models.dataset import ImportModel
    imp = ImportModel(status="processing")
    await task_store.create_import(imp)

    # 异步处理数据集（传 bytes，不传 UploadFile）
    asyncio.create_task(process_dataset_import(imp.import_id, content, filename))

    return DatasetImportResponse(import_id=imp.import_id, status=imp.status)


async def process_dataset_import(import_id: str, content: bytes, filename: str):
    """后台处理数据集导入（真实CVAT解析）"""
    tmp_file_path = None
    try:
        # 将字节内容写入临时文件
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp_file:
            tmp_file.write(content)
            tmp_file_path = tmp_file.name

        # 真实调用CVAT解析器
        from core.utils.cvat_parser import extract_cvat_zip, categorize_cvat_images
        temp_dir, images = extract_cvat_zip(tmp_file_path)
        valid_images, rejected_images = categorize_cvat_images(images)

        # 创建数据集元数据
        from api.models.dataset import DatasetModel
        import uuid
        dataset = DatasetModel(
            dataset_id=str(uuid.uuid4()),
            name=filename.replace(".zip", ""),
            total_images=len(images),
            valid_annotations=len(valid_images),
            rejected_annotations=len(rejected_images),
            import_path=temp_dir,
            status="imported"
        )
        await task_store.create_dataset(dataset)

        # 更新导入记录状态
        await task_store.update_import_status(import_id, "completed", dataset.dataset_id)

    except Exception as e:
        # 更新导入记录状态为失败
        await task_store.update_import_status(import_id, "failed", error=str(e))
    finally:
        # 清理临时zip文件（解压后的目录保留供后续使用）
        if tmp_file_path:
            try:
                os.unlink(tmp_file_path)
            except OSError:
                pass


@router.get("/", response_model=DatasetListResponse)
async def list_datasets():
    """列出所有数据集"""
    datasets = await task_store.list_datasets()
    return DatasetListResponse(datasets=[_dataset_to_schema(d) for d in datasets])


@router.get("/imports/{import_id}", response_model=ImportStatusResponse)
async def get_import_status(import_id: str):
    """查询数据集导入进度"""
    imp = await task_store.get_import(import_id)
    if not imp:
        raise HTTPException(status_code=404, detail="Import not found")
    return ImportStatusResponse(
        import_id=imp.import_id,
        status=imp.status,
        dataset_id=imp.dataset_id,
        error=imp.error,
    )


@router.get("/{dataset_id}/", response_model=DatasetDetailResponse)
async def get_dataset_detail(dataset_id: str):
    """获取数据集详情"""
    dataset = await task_store.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    return DatasetDetailResponse(dataset=_dataset_to_schema(dataset))