"""
SQLite批量INSERT性能测试
验证1000条批量写入耗时<1秒
"""
import pytest
import time
from api.models.store_sqlite import TaskStoreSQLite
from api.models.task import TaskModel, TaskStatus
import tempfile
import os


@pytest.mark.anyio
class TestSQLiteBatchInsert:
    """批量INSERT性能测试"""

    async def test_batch_insert_1000_tasks_performance(self):
        """测试1000条批量INSERT耗时"""
        temp_db = tempfile.mktemp(suffix=".db")
        store = TaskStoreSQLite(temp_db)

        # 准备1000个任务
        tasks = [
            TaskModel(
                template_name="smoking",
                background_ref=f"minio://bg_{i}.jpg",
                object_refs=[f"minio://obj_{i}.png"],
                config={},
                status=TaskStatus.PENDING,
                progress={"batch_id": "test_batch", "batch_index": i}
            )
            for i in range(1000)
        ]

        # 执行批量INSERT
        start = time.time()
        await store.create_batch_tasks_bulk(tasks)
        insert_time = time.time() - start

        # 验证批量INSERT耗时小于1秒
        assert insert_time < 1.0

        print(f"✅ 1000条批量INSERT耗时: {insert_time:.4f}秒")
        print(f"✅ 平均单条耗时: {insert_time/1000:.6f}秒")

        # 验证数据完整性
        task_0 = await store.get_task(tasks[0].task_id)
        assert task_0 is not None
        assert task_0.template_name == "smoking"

        task_999 = await store.get_task(tasks[999].task_id)
        assert task_999 is not None

        os.unlink(temp_db)

    async def test_batch_insert_vs_individual_insert(self):
        """对比批量INSERT和逐条INSERT性能差异"""
        temp_db1 = tempfile.mktemp(suffix="_batch.db")
        temp_db2 = tempfile.mktemp(suffix="_individual.db")

        store_batch = TaskStoreSQLite(temp_db1)
        store_individual = TaskStoreSQLite(temp_db2)

        # 准备500个任务
        tasks = [
            TaskModel(
                template_name="smoking",
                background_ref=f"minio://bg_{i}.jpg",
                object_refs=[],
                config={},
                status=TaskStatus.PENDING
            )
            for i in range(500)
        ]

        # 批量INSERT测试
        start_batch = time.time()
        await store_batch.create_batch_tasks_bulk(tasks)
        time_batch = time.time() - start_batch

        # 逐条INSERT测试
        start_individual = time.time()
        for task in tasks:
            await store_individual.create_task(task)
        time_individual = time.time() - start_individual

        # 验证批量INSERT至少快10倍
        assert time_batch < time_individual / 10

        print(f"✅ 批量INSERT耗时: {time_batch:.4f}秒")
        print(f"✅ 逐条INSERT耗时: {time_individual:.4f}秒")
        print(f"✅ 性能提升: {time_individual/time_batch:.2f}倍")

        os.unlink(temp_db1)
        os.unlink(temp_db2)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "-k", "asyncio"])