"""
SQLite WAL模式并发测试
验证多线程并发写入不阻塞
"""
import pytest
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from api.models.store_sqlite import TaskStoreSQLite
from api.models.task import TaskModel, TaskStatus
import tempfile
import os


@pytest.mark.anyio
class TestSQLiteWAL:
    """WAL模式并发测试"""

    async def test_concurrent_writes_with_wal(self):
        """测试WAL模式下的并发写入性能"""
        temp_db = tempfile.mktemp(suffix=".db")
        store = TaskStoreSQLite(temp_db)

        # 准备1000个任务（分成10组）
        all_tasks = [
            [
                TaskModel(
                    template_name="smoking",
                    background_ref=f"minio://bg_{i}_{j}.jpg",
                    object_refs=[],
                    config={},
                    status=TaskStatus.PENDING
                )
                for j in range(100)
            ]
            for i in range(10)
        ]

        # 并发写入测试（10个线程并发）
        start = time.time()

        async def write_batch(tasks_batch):
            await store.create_batch_tasks_bulk(tasks_batch)

        # 并发执行10个批量写入
        await asyncio.gather(*[write_batch(batch) for batch in all_tasks])

        concurrent_time = time.time() - start

        # 验证并发写入耗时小于5秒（单线程批量写入约0.1秒，10线程并发约0.5-2秒）
        assert concurrent_time < 5.0

        print(f"✅ 10线程并发写入1000条耗时: {concurrent_time:.4f}秒")

        # 验证数据完整性
        total_tasks = 0
        for batch in all_tasks:
            for task in batch:
                retrieved = await store.get_task(task.task_id)
                if retrieved:
                    total_tasks += 1

        assert total_tasks == 1000

        os.unlink(temp_db)

    async def test_wal_vs_default_mode(self):
        """对比WAL模式和默认模式的并发性能"""
        temp_db1 = tempfile.mktemp(suffix="_wal.db")
        temp_db2 = tempfile.mktemp(suffix="_default.db")

        # WAL模式数据库
        store_wal = TaskStoreSQLite(temp_db1)

        # 默认模式数据库（临时禁用WAL）
        import sqlite3
        conn_default = sqlite3.connect(temp_db2)
        conn_default.execute("PRAGMA journal_mode=DELETE")  # 默认模式
        conn_default.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                template_name TEXT NOT NULL,
                background_ref TEXT NOT NULL,
                object_refs TEXT NOT NULL,
                config TEXT NOT NULL,
                status TEXT NOT NULL,
                progress TEXT,
                result_refs TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn_default.commit()
        conn_default.close()

        # 准备500个任务（分成5组）
        all_tasks = [
            [
                TaskModel(
                    template_name="smoking",
                    background_ref=f"minio://bg_{i}_{j}.jpg",
                    object_refs=[],
                    config={},
                    status=TaskStatus.PENDING
                )
                for j in range(100)
            ]
            for i in range(5)
        ]

        # WAL模式并发写入
        async def write_wal(tasks_batch):
            await store_wal.create_batch_tasks_bulk(tasks_batch)

        start_wal = time.time()
        await asyncio.gather(*[write_wal(batch) for batch in all_tasks])
        time_wal = time.time() - start_wal

        # 默认模式并发写入（模拟）
        # 由于默认模式会阻塞，这里只测试单线程性能对比
        start_default = time.time()
        for batch in all_tasks:
            for task in batch:
                conn_default = sqlite3.connect(temp_db2)
                conn_default.execute("""
                    INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    task.task_id, task.template_name, task.background_ref,
                    '[]', '{}', 'pending', '{}', None, None,
                    task.created_at.isoformat(), task.updated_at.isoformat()
                ))
                conn_default.commit()
                conn_default.close()
        time_default = time.time() - start_default

        print(f"✅ WAL模式并发写入耗时: {time_wal:.4f}秒")
        print(f"✅ 默认模式逐条写入耗时: {time_default:.4f}秒")

        os.unlink(temp_db1)
        os.unlink(temp_db2)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "-k", "asyncio"])