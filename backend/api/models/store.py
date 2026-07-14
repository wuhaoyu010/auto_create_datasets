# backend/api/models/store.py
from typing import Dict, Optional, List
from api.models.task import TaskModel, ImportModel, BatchTaskModel, TaskStatus
import asyncio
from datetime import datetime
from collections import Counter


class TaskStore:
    """任务存储（内存实现，生产环境应使用Redis或数据库）"""

    def __init__(self):
        self._tasks: Dict[str, TaskModel] = {}
        self._imports: Dict[str, ImportModel] = {}
        self._batch_tasks: Dict[str, BatchTaskModel] = {}
        self._lock = asyncio.Lock()

    async def create_task(self, task: TaskModel) -> TaskModel:
        """创建任务"""
        async with self._lock:
            self._tasks[task.task_id] = task
            return task

    async def get_task(self, task_id: str) -> Optional[TaskModel]:
        """获取任务"""
        return self._tasks.get(task_id)

    async def update_task_status(
        self,
        task_id: str,
        status: TaskStatus,
        progress: Optional[Dict] = None,
        result_refs: Optional[Dict] = None,
        error: Optional[str] = None
    ) -> Optional[TaskModel]:
        """更新任务状态"""
        async with self._lock:
            task = self._tasks.get(task_id)
            if task:
                task.status = status
                if progress:
                    task.progress = progress
                if result_refs:
                    task.result_refs = result_refs
                if error:
                    task.error = error
                task.updated_at = datetime.utcnow()
                return task
            return None

    async def create_import(self, imp: ImportModel) -> ImportModel:
        """创建导入"""
        async with self._lock:
            self._imports[imp.import_id] = imp
            return imp

    async def get_import(self, import_id: str) -> Optional[ImportModel]:
        """获取导入"""
        return self._imports.get(import_id)

    async def create_batch_task(self, batch: BatchTaskModel) -> BatchTaskModel:
        """创建批量任务"""
        async with self._lock:
            self._batch_tasks[batch.batch_id] = batch
            return batch

    async def get_batch_task(self, batch_id: str) -> Optional[BatchTaskModel]:
        """获取批量任务"""
        return self._batch_tasks.get(batch_id)

    async def get_batch_progress(self, batch_id: str) -> Dict:
        """
        获取批量任务进度聚合（Task 17.3）

        Args:
            batch_id: 批量任务ID

        Returns:
            进度聚合信息 {
                total_tasks, completed, failed, running, pending,
                success_rate, avg_duration_seconds
            }
        """
        batch = self._batch_tasks.get(batch_id)
        if not batch:
            return {}

        # 获取所有任务状态
        task_ids = batch.task_ids
        status_counts = Counter()
        durations = []

        for task_id in task_ids:
            task = self._tasks.get(task_id)
            if task:
                status_counts[task.status] += 1

                # 计算时长（仅完成的任务）
                if task.status == TaskStatus.COMPLETED and task.updated_at and task.created_at:
                    duration = (task.updated_at - task.created_at).total_seconds()
                    durations.append(duration)

        # 计算聚合指标
        total_tasks = len(task_ids)
        completed = status_counts.get(TaskStatus.COMPLETED, 0)
        failed = status_counts.get(TaskStatus.FAILED, 0)
        running = status_counts.get(TaskStatus.RUNNING, 0)
        pending = status_counts.get(TaskStatus.PENDING, 0)

        # 成功率
        finished_tasks = completed + failed
        success_rate = (completed / finished_tasks * 100) if finished_tasks > 0 else None

        # 平均时长
        avg_duration = (sum(durations) / len(durations)) if durations else None

        return {
            "total_tasks": total_tasks,
            "completed": completed,
            "failed": failed,
            "running": running,
            "pending": pending,
            "success_rate": success_rate,
            "avg_duration_seconds": avg_duration
        }

    async def get_tasks_by_batch(self, batch_id: str) -> List[TaskModel]:
        """获取批量任务的所有子任务"""
        batch = self._batch_tasks.get(batch_id)
        if not batch:
            return []

        tasks = []
        for task_id in batch.task_ids:
            task = self._tasks.get(task_id)
            if task:
                tasks.append(task)

        return tasks


# 全局存储实例
task_store = TaskStore()