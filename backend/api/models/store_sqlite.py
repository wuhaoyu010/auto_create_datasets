"""
TaskStore SQLite实现（替代内存存储）
持久化任务状态，重启不丢失
"""
import sqlite3
import asyncio
from typing import Dict, Optional, List
from datetime import datetime
from pathlib import Path
from api.models.task import TaskModel, BatchTaskModel, TaskStatus
from api.models.dataset import DatasetModel, ImportModel
import json


class TaskStoreSQLite:
    """任务存储（SQLite持久化）"""

    def __init__(self, db_path: str = "data/tasks.db"):
        """
        初始化SQLite存储

        Args:
            db_path: SQLite数据库文件路径
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._init_db()

    def _init_db(self):
        """初始化数据库表（开启WAL模式缓解并发写锁）"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # 开启WAL模式（Write-Ahead Logging）缓解并发写锁
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")  # 降低同步级别提升性能
        cursor.execute("PRAGMA busy_timeout=5000")   # 写锁等待5秒
        cursor.execute("PRAGMA foreign_keys=ON")     # 启用外键约束

        # 创建任务表
        cursor.execute("""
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

        # 创建批量任务表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS batch_tasks (
                batch_id TEXT PRIMARY KEY,
                template_name TEXT NOT NULL,
                total_tasks INTEGER NOT NULL,
                task_ids TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # 创建数据集元数据表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS datasets (
                dataset_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                total_images INTEGER,
                valid_annotations INTEGER,
                rejected_annotations INTEGER,
                import_path TEXT,
                status TEXT,
                created_at TEXT
            )
        """)

        # 创建导入记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS imports (
                import_id TEXT PRIMARY KEY,
                status TEXT,
                dataset_id TEXT,
                error TEXT,
                created_at TEXT
            )
        """)

        # --- 合成数据集平台表 (syn_*) ---

        # 项目表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_projects (
                project_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                class_schema TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 缺陷样本表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_defect_samples (
                defect_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_image_path TEXT,
                source_annotation TEXT,
                extracted_png_path TEXT,
                class_name TEXT NOT NULL,
                annotation_type TEXT,
                angle REAL DEFAULT 0,
                width INTEGER,
                height INTEGER,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES syn_projects(project_id)
            )
        """)

        # 背景图表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_background_images (
                bg_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                image_path TEXT NOT NULL,
                width INTEGER,
                height INTEGER,
                source TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES syn_projects(project_id)
            )
        """)

        # 批量作业表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_batch_jobs (
                job_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                total_tasks INTEGER,
                completed INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0,
                running INTEGER DEFAULT 0,
                pending INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                config TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES syn_projects(project_id)
            )
        """)

        # 子任务表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_subtasks (
                task_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                background_id TEXT NOT NULL,
                defect_ids TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                result_path TEXT,
                error TEXT,
                annotations TEXT,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (job_id) REFERENCES syn_batch_jobs(job_id),
                FOREIGN KEY (background_id) REFERENCES syn_background_images(bg_id)
            )
        """)

        # 审核项表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_review_items (
                item_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                image_path TEXT NOT NULL,
                annotations TEXT NOT NULL,
                auto_score REAL,
                auto_issues TEXT,
                status TEXT DEFAULT 'pending',
                manual_reviewer TEXT,
                manual_comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES syn_subtasks(task_id)
            )
        """)

        # 数据集版本表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS syn_dataset_versions (
                version_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                job_id TEXT,
                version_tag TEXT,
                total_images INTEGER,
                split_config TEXT,
                export_formats TEXT,
                file_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES syn_projects(project_id)
            )
        """)

        conn.commit()
        conn.close()

    async def create_batch_tasks_bulk(self, tasks: List[TaskModel]) -> List[TaskModel]:
        """
        批量创建任务（单次INSERT替代N次）

        Args:
            tasks: 任务列表

        Returns:
            创建的任务列表
        """
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            # 准备批量INSERT数据
            task_data = [
                (
                    task.task_id,
                    task.template_name,
                    task.background_ref,
                    json.dumps(task.object_refs),
                    json.dumps(task.config),
                    task.status.value if hasattr(task.status, 'value') else task.status,
                    json.dumps(task.progress),
                    json.dumps(task.result_refs) if task.result_refs else None,
                    task.error,
                    task.created_at.isoformat(),
                    task.updated_at.isoformat()
                )
                for task in tasks
            ]

            # 单次批量INSERT（替代N次逐条INSERT）
            cursor.executemany("""
                INSERT INTO tasks (
                    task_id, template_name, background_ref, object_refs, config,
                    status, progress, result_refs, error, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, task_data)

            conn.commit()
            conn.close()
            return tasks

    async def create_task(self, task: TaskModel) -> TaskModel:
        """创建任务"""
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO tasks (
                    task_id, template_name, background_ref, object_refs, config,
                    status, progress, result_refs, error, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task.task_id,
                task.template_name,
                task.background_ref,
                json.dumps(task.object_refs),
                json.dumps(task.config),
                task.status.value if hasattr(task.status, 'value') else task.status,
                json.dumps(task.progress),
                json.dumps(task.result_refs) if task.result_refs else None,
                task.error,
                task.created_at.isoformat(),
                task.updated_at.isoformat()
            ))

            conn.commit()
            conn.close()
            return task

    async def get_task(self, task_id: str) -> Optional[TaskModel]:
        """获取任务"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT task_id, template_name, background_ref, object_refs, config,
                   status, progress, result_refs, error, created_at, updated_at
            FROM tasks WHERE task_id = ?
        """, (task_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return TaskModel(
            task_id=row[0],
            template_name=row[1],
            background_ref=row[2],
            object_refs=json.loads(row[3]),
            config=json.loads(row[4]),
            status=TaskStatus(row[5]),
            progress=json.loads(row[6]) if row[6] else {},
            result_refs=json.loads(row[7]) if row[7] else {},
            error=row[8],
            created_at=datetime.fromisoformat(row[9]),
            updated_at=datetime.fromisoformat(row[10])
        )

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
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            # 先获取当前任务
            task = await self.get_task(task_id)
            if not task:
                conn.close()
                return None

            # 更新字段
            updated_progress = progress if progress else task.progress
            updated_result_refs = result_refs if result_refs else task.result_refs
            updated_error = error if error else task.error

            cursor.execute("""
                UPDATE tasks
                SET status = ?, progress = ?, result_refs = ?, error = ?, updated_at = ?
                WHERE task_id = ?
            """, (
                status.value,
                json.dumps(updated_progress),
                json.dumps(updated_result_refs) if updated_result_refs else None,
                updated_error,
                datetime.utcnow().isoformat(),
                task_id
            ))

            conn.commit()
            conn.close()

            return await self.get_task(task_id)

    async def get_tasks_by_batch(self, batch_id: str) -> List[TaskModel]:
        """获取批量任务的所有子任务"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT task_id, template_name, background_ref, object_refs, config,
                   status, progress, result_refs, error, created_at, updated_at
            FROM tasks WHERE progress LIKE ?
        """, (f'%"{batch_id}"%',))

        rows = cursor.fetchall()
        conn.close()

        tasks = []
        for row in rows:
            tasks.append(TaskModel(
                task_id=row[0],
                template_name=row[1],
                background_ref=row[2],
                object_refs=json.loads(row[3]),
                config=json.loads(row[4]),
                status=TaskStatus(row[5]),
                progress=json.loads(row[6]) if row[6] else {},
                result_refs=json.loads(row[7]) if row[7] else {},
                error=row[8],
                created_at=datetime.fromisoformat(row[9]),
                updated_at=datetime.fromisoformat(row[10])
            ))

        return tasks

    async def create_batch_task(self, batch: BatchTaskModel) -> BatchTaskModel:
        """创建批量任务"""
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO batch_tasks (
                    batch_id, template_name, total_tasks, task_ids, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                batch.batch_id,
                batch.template_name,
                batch.total_tasks,
                json.dumps(batch.task_ids),
                batch.status,
                batch.created_at.isoformat()
            ))

            conn.commit()
            conn.close()
            return batch

    async def get_batch_task(self, batch_id: str) -> Optional[BatchTaskModel]:
        """获取批量任务"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT batch_id, template_name, total_tasks, task_ids, status, created_at
            FROM batch_tasks WHERE batch_id = ?
        """, (batch_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return BatchTaskModel(
            batch_id=row[0],
            template_name=row[1],
            total_tasks=row[2],
            task_ids=json.loads(row[3]),
            status=row[4],
            created_at=datetime.fromisoformat(row[5])
        )

    async def get_batch_progress(self, batch_id: str) -> Dict:
        """获取批量任务进度"""
        tasks = await self.get_tasks_by_batch(batch_id)

        status_counts = {}
        for status in TaskStatus:
            status_counts[status.value] = 0

        durations = []
        for task in tasks:
            status_counts[task.status.value] += 1

            if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                duration = (task.updated_at - task.created_at).total_seconds()
                durations.append(duration)

        completed = status_counts[TaskStatus.COMPLETED.value]
        failed = status_counts[TaskStatus.FAILED.value]
        finished = completed + failed

        success_rate = None
        if finished > 0:
            success_rate = (completed / finished) * 100

        avg_duration = None
        if durations:
            avg_duration = sum(durations) / len(durations)

        return {
            "total_tasks": len(tasks),
            "completed": completed,
            "failed": failed,
            "running": status_counts[TaskStatus.RUNNING.value],
            "pending": status_counts[TaskStatus.PENDING.value],
            "success_rate": success_rate,
            "avg_duration_seconds": avg_duration
        }

    async def create_import(self, import_record: ImportModel) -> ImportModel:
        """创建导入记录"""
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO imports (
                    import_id, status, dataset_id, error, created_at
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                import_record.import_id,
                import_record.status,
                import_record.dataset_id,
                import_record.error,
                import_record.created_at.isoformat()
            ))

            conn.commit()
            conn.close()
            return import_record

    async def update_import_status(
        self,
        import_id: str,
        status: str,
        dataset_id: Optional[str] = None,
        error: Optional[str] = None
    ) -> Optional[ImportModel]:
        """更新导入记录状态"""
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                UPDATE imports
                SET status = ?, dataset_id = ?, error = ?
                WHERE import_id = ?
            """, (status, dataset_id, error, import_id))

            conn.commit()
            conn.close()

            return await self.get_import(import_id)

    async def get_import(self, import_id: str) -> Optional[ImportModel]:
        """获取导入记录"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT import_id, status, dataset_id, error, created_at
            FROM imports WHERE import_id = ?
        """, (import_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return ImportModel(
            import_id=row[0],
            status=row[1],
            dataset_id=row[2],
            error=row[3],
            created_at=datetime.fromisoformat(row[4])
        )

    async def create_dataset(self, dataset: DatasetModel) -> DatasetModel:
        """创建数据集记录"""
        async with self._lock:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO datasets (
                    dataset_id, name, total_images, valid_annotations,
                    rejected_annotations, import_path, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                dataset.dataset_id,
                dataset.name,
                dataset.total_images,
                dataset.valid_annotations,
                dataset.rejected_annotations,
                dataset.import_path,
                dataset.status,
                dataset.created_at.isoformat()
            ))

            conn.commit()
            conn.close()
            return dataset

    async def get_dataset(self, dataset_id: str) -> Optional[DatasetModel]:
        """获取数据集记录"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT dataset_id, name, total_images, valid_annotations,
                   rejected_annotations, import_path, status, created_at
            FROM datasets WHERE dataset_id = ?
        """, (dataset_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return DatasetModel(
            dataset_id=row[0],
            name=row[1],
            total_images=row[2],
            valid_annotations=row[3],
            rejected_annotations=row[4],
            import_path=row[5],
            status=row[6],
            created_at=datetime.fromisoformat(row[7])
        )

    async def list_datasets(self) -> List[DatasetModel]:
        """列出所有数据集"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT dataset_id, name, total_images, valid_annotations,
                   rejected_annotations, import_path, status, created_at
            FROM datasets ORDER BY created_at DESC
        """)

        rows = cursor.fetchall()
        conn.close()

        return [
            DatasetModel(
                dataset_id=row[0],
                name=row[1],
                total_images=row[2],
                valid_annotations=row[3],
                rejected_annotations=row[4],
                import_path=row[5],
                status=row[6],
                created_at=datetime.fromisoformat(row[7])
            )
            for row in rows
        ]


# 全局实例（替代原来的内存task_store）
task_store = TaskStoreSQLite()