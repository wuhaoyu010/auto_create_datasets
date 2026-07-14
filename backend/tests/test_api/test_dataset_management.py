"""
数据集元数据管理单元测试
"""
import pytest
from api.models.dataset import DatasetModel, ImportModel
from api.models.store_sqlite import TaskStoreSQLite
import tempfile
import os


@pytest.mark.anyio
async def test_create_dataset():
    """测试创建数据集记录"""
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    dataset = DatasetModel(
        name="test_dataset",
        total_images=100,
        valid_annotations=80,
        rejected_annotations=20,
        import_path="/tmp/test_dataset",
        status="imported"
    )

    created = await store.create_dataset(dataset)

    assert created.dataset_id == dataset.dataset_id
    assert created.name == "test_dataset"
    assert created.total_images == 100

    # 清理
    os.unlink(temp_db)


@pytest.mark.anyio
async def test_get_dataset():
    """测试获取数据集记录"""
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    dataset = DatasetModel(
        name="test_dataset",
        total_images=100,
        valid_annotations=80,
        rejected_annotations=20,
        import_path="/tmp/test_dataset",
        status="imported"
    )

    await store.create_dataset(dataset)

    retrieved = await store.get_dataset(dataset.dataset_id)

    assert retrieved is not None
    assert retrieved.dataset_id == dataset.dataset_id
    assert retrieved.name == "test_dataset"

    # 清理
    os.unlink(temp_db)


@pytest.mark.anyio
async def test_list_datasets():
    """测试列出所有数据集"""
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    # 创建多个数据集
    dataset1 = DatasetModel(
        name="dataset_1",
        total_images=100,
        valid_annotations=80,
        rejected_annotations=20,
        import_path="/tmp/dataset1",
        status="imported"
    )
    dataset2 = DatasetModel(
        name="dataset_2",
        total_images=50,
        valid_annotations=40,
        rejected_annotations=10,
        import_path="/tmp/dataset2",
        status="imported"
    )

    await store.create_dataset(dataset1)
    await store.create_dataset(dataset2)

    datasets = await store.list_datasets()

    assert len(datasets) == 2
    assert datasets[0].name in ["dataset_1", "dataset_2"]

    # 清理
    os.unlink(temp_db)


@pytest.mark.anyio
async def test_create_import():
    """测试创建导入记录"""
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    imp = ImportModel()
    created = await store.create_import(imp)

    assert created.import_id == imp.import_id
    assert created.status == "pending"

    # 清理
    os.unlink(temp_db)


@pytest.mark.anyio
async def test_update_import_status():
    """测试更新导入记录状态"""
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    imp = ImportModel()
    await store.create_import(imp)

    # 更新状态为completed
    dataset = DatasetModel(
        name="test_dataset",
        total_images=100,
        valid_annotations=80,
        rejected_annotations=20,
        import_path="/tmp/test_dataset",
        status="imported"
    )
    await store.create_dataset(dataset)

    updated = await store.update_import_status(imp.import_id, "completed", dataset.dataset_id)

    assert updated is not None
    assert updated.status == "completed"
    assert updated.dataset_id == dataset.dataset_id

    # 清理
    os.unlink(temp_db)