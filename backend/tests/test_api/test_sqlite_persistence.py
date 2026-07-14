"""
SQLite存储持久化测试
验证重启后数据不丢失
"""
import pytest
import asyncio
from pathlib import Path
from api.models.store_sqlite import TaskStoreSQLite
from api.models.task import TaskModel, TaskStatus, BatchTaskModel
import tempfile
import os


@pytest.mark.anyio
class TestSQLitePersistence:
    """SQLite持久化测试"""

    async def test_sqlite_persistence_after_restart(self):
        """测试重启后数据持久化"""
        # 使用临时数据库
        temp_db = tempfile.mktemp(suffix=".db")
        store1 = TaskStoreSQLite(temp_db)

        # 创建任务
        task = TaskModel(
            template_name="smoking",
            background_ref="minio://bg.jpg",
            object_refs=["minio://obj.png"],
            config={"skip_inpaint": True},
            status=TaskStatus.PENDING
        )

        created_task = await store1.create_task(task)
        task_id = created_task.task_id

        # 验证任务存在
        retrieved_task = await store1.get_task(task_id)
        assert retrieved_task is not None
        assert retrieved_task.template_name == "smoking"

        # 模拟重启：创建新的store实例（使用同一个db文件）
        store2 = TaskStoreSQLite(temp_db)

        # 验证重启后数据仍然存在
        task_after_restart = await store2.get_task(task_id)
        assert task_after_restart is not None
        assert task_after_restart.template_name == "smoking"
        assert task_after_restart.status == TaskStatus.PENDING

        # 清理
        os.unlink(temp_db)

    async def test_sqlite_task_update(self):
        """测试任务状态更新"""
        temp_db = tempfile.mktemp(suffix=".db")
        store = TaskStoreSQLite(temp_db)

        # 创建任务
        task = TaskModel(
            template_name="smoking",
            background_ref="minio://bg.jpg",
            object_refs=["minio://obj.png"],
            config={},
            status=TaskStatus.PENDING
        )
        await store.create_task(task)

        # 更新状态
        await store.update_task_status(
            task.task_id,
            TaskStatus.COMPLETED,
            result_refs={"yolo": "minio://result.txt"}
        )

        # 验证更新
        updated_task = await store.get_task(task.task_id)
        assert updated_task.status == TaskStatus.COMPLETED
        assert updated_task.result_refs["yolo"] == "minio://result.txt"

        # 清理
        os.unlink(temp_db)

    async def test_sqlite_batch_task(self):
        """测试批量任务存储"""
        temp_db = tempfile.mktemp(suffix=".db")
        store = TaskStoreSQLite(temp_db)

        # 创建批量任务
        batch = BatchTaskModel(
            template_name="smoking",
            total_tasks=10,
            task_ids=["t1", "t2", "t3"]
        )
        await store.create_batch_task(batch)

        # 验证批量任务
        retrieved_batch = await store.get_batch_task(batch.batch_id)
        assert retrieved_batch is not None
        assert retrieved_batch.total_tasks == 10
        assert len(retrieved_batch.task_ids) == 3

        # 清理
        os.unlink(temp_db)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])