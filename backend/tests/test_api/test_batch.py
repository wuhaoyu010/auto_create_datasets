"""
批量任务测试（Task 17.5）
验证批量任务创建、进度查询和吞吐量
"""
import pytest
import asyncio
import time
from api.models.task import TaskModel, TaskStatus, BatchTaskModel
from api.models.store import task_store
from core.utils.asset_selector import AssetSelector
from core.utils.storage import MinIOStorage


@pytest.mark.anyio
class TestBatchTasks:
    """批量任务测试类"""

    def setup_method(self):
        """测试前清理存储（sync fixture）"""
        task_store._tasks.clear()
        task_store._batch_tasks.clear()

    async def test_asset_selector_basic(self):
        """测试素材选择器基本功能（Task 17.2）"""
        storage = MinIOStorage()
        selector = AssetSelector(storage)

        # 加载素材库
        library = selector.load_asset_library()
        assert len(library) > 0

        # 测试获取分类素材
        smoking_assets = selector.get_category_assets("smoking_objects")
        assert len(smoking_assets) == 5

        # 测试随机选取
        selected = selector.random_select("smoking_objects", 3)
        assert len(selected) == 3
        assert all(ref.startswith("minio://") for ref in selected)

    async def test_asset_selector_no_duplicates(self):
        """测试素材选择器不允许重复"""
        storage = MinIOStorage()
        selector = AssetSelector(storage)

        # 不允许重复，选取数量超过实际数量应失败
        with pytest.raises(ValueError):
            selector.random_select("smoking_objects", 10, allow_duplicates=False)

        # 允许重复，可以选取任意数量
        selected = selector.random_select("smoking_objects", 10, allow_duplicates=True)
        assert len(selected) == 10

    async def test_batch_task_create_model(self):
        """测试批量任务模型创建"""
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=10,
            task_ids=["task1", "task2", "task3"]
        )

        assert batch.template_name == "smoking"
        assert batch.total_tasks == 10
        assert len(batch.task_ids) == 3
        assert batch.status == "pending"
        assert batch.batch_id is not None

    async def test_store_batch_task(self):
        """测试批量任务存储"""
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=5,
            task_ids=["t1", "t2", "t3", "t4", "t5"]
        )

        # 创建批量任务
        created_batch = await task_store.create_batch_task(batch)
        assert created_batch.batch_id == batch.batch_id

        # 获取批量任务
        retrieved_batch = await task_store.get_batch_task(batch.batch_id)
        assert retrieved_batch is not None
        assert retrieved_batch.template_name == "smoking"
        assert len(retrieved_batch.task_ids) == 5

    async def test_batch_progress_aggregation(self):
        """测试批量进度聚合（Task 17.3）"""
        # 创建批量任务
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=10,
            task_ids=[]
        )

        # 创建10个子任务
        for i in range(10):
            task = TaskModel(
                template_name="smoking",
                background_ref="minio://bg.jpg",
                object_refs=["minio://obj.png"],
                status=TaskStatus.PENDING,
                progress={"batch_id": batch.batch_id, "batch_index": i}
            )
            await task_store.create_task(task)
            batch.task_ids.append(task.task_id)

        await task_store.create_batch_task(batch)

        # 更新部分任务状态
        # 3个完成
        for i in range(3):
            await task_store.update_task_status(
                batch.task_ids[i],
                TaskStatus.COMPLETED,
                result_refs={"yolo": "minio://result.txt"}
            )

        # 2个失败
        for i in range(3, 5):
            await task_store.update_task_status(
                batch.task_ids[i],
                TaskStatus.FAILED,
                error="Test error"
            )

        # 2个运行中
        for i in range(5, 7):
            await task_store.update_task_status(
                batch.task_ids[i],
                TaskStatus.RUNNING
            )

        # 查询批量进度
        progress = await task_store.get_batch_progress(batch.batch_id)

        assert progress["total_tasks"] == 10
        assert progress["completed"] == 3
        assert progress["failed"] == 2
        assert progress["running"] == 2
        assert progress["pending"] == 3

        # 成功率
        finished_tasks = 3 + 2
        expected_rate = (3 / finished_tasks * 100)
        assert abs(progress["success_rate"] - expected_rate) < 0.01

    async def test_batch_task_100_tasks_throughput(self):
        """测试100张合成图吞吐量（Task 17.5核心）"""
        storage = MinIOStorage(
            endpoint="localhost:9000",
            access_key="minioadmin",
            secret_key="minioadmin"
        )
        selector = AssetSelector(storage)

        # 创建批量任务
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=100
        )

        # 随机选取100个背景（允许重复）
        backgrounds = selector.random_select(
            "backgrounds_indoor",
            100,
            allow_duplicates=True
        )
        assert len(backgrounds) == 100

        # 随机选取对象
        object_refs = selector.random_select("smoking_objects", 1)
        assert len(object_refs) == 1

        # 创建100个任务
        start_time = time.time()
        task_ids = []

        for i, bg_ref in enumerate(backgrounds):
            task = TaskModel(
                template_name="smoking",
                background_ref=bg_ref,
                object_refs=object_refs,
                status=TaskStatus.PENDING,
                progress={"batch_id": batch.batch_id, "batch_index": i}
            )
            await task_store.create_task(task)
            task_ids.append(task.task_id)

        batch.task_ids = task_ids
        await task_store.create_batch_task(batch)

        create_duration = time.time() - start_time

        # 验证创建性能（应在1秒内完成100个任务创建）
        assert create_duration < 1.0
        print(f"✅ 100个任务创建耗时: {create_duration:.2f}秒")

        # 验证批量进度查询性能
        start_time = time.time()
        progress = await task_store.get_batch_progress(batch.batch_id)
        query_duration = time.time() - start_time

        assert query_duration < 0.1  # 查询应在100ms内完成
        assert progress["total_tasks"] == 100
        assert progress["pending"] == 100
        print(f"✅ 100个任务进度查询耗时: {query_duration:.2f}秒")

    async def test_batch_task_validation(self):
        """测试批量任务配置验证"""
        storage = MinIOStorage()
        selector = AssetSelector(storage)

        # 测试有效配置
        assert selector.validate_selection("smoking_objects", 3, False) is True

        # 测试无效配置（数量超限）
        assert selector.validate_selection("smoking_objects", 10, False) is False

        # 测试无效分类
        assert selector.validate_selection("invalid_category", 1, False) is False

    async def test_get_tasks_by_batch(self):
        """测试获取批量任务的所有子任务"""
        # 创建批量任务
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=5,
            task_ids=[]
        )

        # 创建5个子任务
        for i in range(5):
            task = TaskModel(
                template_name="smoking",
                background_ref=f"minio://bg_{i}.jpg",
                object_refs=["minio://obj.png"],
                status=TaskStatus.PENDING
            )
            await task_store.create_task(task)
            batch.task_ids.append(task.task_id)

        await task_store.create_batch_task(batch)

        # 获取批量任务的所有子任务
        tasks = await task_store.get_tasks_by_batch(batch.batch_id)
        assert len(tasks) == 5
        assert all(task.template_name == "smoking" for task in tasks)


if __name__ == "__main__":
    # 直接运行测试
    pytest.main([__file__, "-v", "-s"])