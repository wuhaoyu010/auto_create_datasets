"""BatchWorker 测试

验证 BatchWorker 的核心行为：
- 单个子任务执行（成功/失败）
- 输出图片文件保存
- 子任务状态更新（completed/failed）
- 数据增强集成
- run_job 循环执行整个作业
- 作业状态自动更新
- annotations 持久化

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
背景图与缺陷PNG路径均不存在时由 worker 创建占位图，保证测试可在
无真实素材的环境下运行。
"""
import os
import tempfile

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")


@pytest.fixture
def db_path():
    path = tempfile.mktemp(suffix=".db")
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def setup(db_path, tmp_path):
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(db_path)
    from core.project.manager import ProjectManager
    from core.project.models import ClassSchema
    from core.asset_library.defect_store import DefectStore
    from core.asset_library.background_store import BackgroundStore
    from core.batch_job.manager import BatchJobManager
    from core.batch_job.models import SynthesisConfig
    from core.batch_job.worker import BatchWorker

    pm = ProjectManager(db_path)
    pm.create_project("test", [ClassSchema("smoke", "box", "#FF0000")])
    project_id = pm.list_projects()[0].project_id

    ds = DefectStore(db_path)
    defect_ids = []
    for i in range(5):
        d = ds.add(
            project_id,
            "smoke",
            annotation_type="box",
            extracted_png_path=None,
            width=30,
            height=30,
        )
        defect_ids.append(d.defect_id)

    bs = BackgroundStore(db_path)
    bg_ids = []
    for i in range(3):
        b = bs.add(project_id, f"/path/bg_{i}.jpg", width=200, height=200)
        bg_ids.append(b.bg_id)

    output_dir = str(tmp_path / "output")
    manager = BatchJobManager(db_path)
    worker = BatchWorker(db_path, output_dir)

    return {
        "manager": manager,
        "worker": worker,
        "project_id": project_id,
        "bg_ids": bg_ids,
        "defect_ids": defect_ids,
        "output_dir": output_dir,
    }


class TestWorkerExecute:
    """execute 单子任务执行相关测试"""

    def test_execute_single_subtask(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        assert subtask is not None

        ok = worker.execute(subtask)
        assert ok is True

    def test_execute_saves_image(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]
        output_dir = setup["output_dir"]

        config = SynthesisConfig(target_count=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        worker.execute(subtask)

        output_path = os.path.join(output_dir, f"{subtask.task_id}.jpg")
        assert os.path.exists(output_path)
        # 文件非空
        assert os.path.getsize(output_path) > 0

    def test_execute_updates_status(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        worker.execute(subtask)

        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1
        assert completed[0].task_id == subtask.task_id
        assert completed[0].result_path is not None
        assert completed[0].completed_at is not None

    def test_execute_with_augmentation(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=1, aug_preset="random")
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        ok = worker.execute(subtask, config)
        assert ok is True

        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

    def test_execute_invalid_background(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        # 修改 background_id 为不存在的值（SubTask 是 dataclass，可直接改字段）
        subtask.background_id = "nonexistent_bg_id"

        ok = worker.execute(subtask)
        assert ok is False

        failed = manager.list_subtasks(job.job_id, status="failed")
        assert len(failed) == 1
        assert failed[0].task_id == subtask.task_id
        assert failed[0].error is not None
        assert "nonexistent_bg_id" in failed[0].error

    def test_execute_creates_annotations(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=1)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        worker.execute(subtask)

        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1
        annotations = completed[0].annotations
        assert annotations is not None
        assert isinstance(annotations, list)
        assert len(annotations) >= 1
        ann = annotations[0]
        assert "class_name" in ann
        assert "bbox" in ann
        assert ann["class_name"] == "smoke"
        assert len(ann["bbox"]) == 4


class TestWorkerRunJob:
    """run_job 整作业执行相关测试"""

    def test_run_job_complete(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=3)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        result = worker.run_job(job.job_id, config)

        assert result["total"] == 3
        assert result["completed"] == 3
        assert result["failed"] == 0

    def test_run_job_updates_job_status(self, setup):
        from core.batch_job.models import SynthesisConfig

        manager = setup["manager"]
        worker = setup["worker"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        config = SynthesisConfig(target_count=2)
        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        worker.run_job(job.job_id, config)

        updated = manager.get_job(job.job_id)
        assert updated.status == "completed"
        assert updated.completed == 2
        assert updated.pending == 0
        assert updated.running == 0


class TestWorkerQwenVLReview:
    """QwenVL 质量评分集成测试（Phase 4）

    覆盖场景：
    - enable_auto_filter=False（默认）：不评分，不入队
    - enable_auto_filter=True 但后端不可用：评分跳过，任务仍完成
    - 高分（>=0.6）：任务完成，不入审核队列
    - 低分（<0.6）：任务完成，入审核队列（含 auto_score/auto_issues）
    - 评分抛异常：任务仍完成（评分不影响子任务状态）
    """

    def _create_job_and_subtask(self, setup, config):
        """辅助：创建作业并取出一个子任务"""
        manager = setup["manager"]
        project_id = setup["project_id"]
        bg_ids = setup["bg_ids"]
        defect_ids = setup["defect_ids"]

        job = manager.create_job(
            project_id=project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool={"smoke": defect_ids},
        )
        subtask = manager.get_next_subtask(job.job_id)
        return job, subtask

    def test_review_disabled_by_default(self, setup):
        """enable_auto_filter=False（默认）时不评分，不入审核队列"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]

        config = SynthesisConfig(target_count=1)  # enable_auto_filter 默认 False
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True

        # 任务完成
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列为空
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 0

    def test_review_backend_unavailable(self, setup, monkeypatch):
        """enable_auto_filter=True 但 QwenVL 后端不可用时，评分跳过，任务仍完成"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]

        # mock 后端不可用
        monkeypatch.setattr(worker, "_get_qwenvl_backend", lambda: None)

        config = SynthesisConfig(target_count=1, enable_auto_filter=True)
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True

        # 任务完成
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列为空（后端不可用，未评分）
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 0

    def test_review_high_score_no_enqueue(self, setup, monkeypatch):
        """高分（>=0.6）不入审核队列，任务完成"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]

        # mock 评分返回高分
        monkeypatch.setattr(
            worker,
            "_review_image",
            lambda image: {"score": 0.85, "issues": [], "text": "ok"},
        )

        config = SynthesisConfig(target_count=1, enable_auto_filter=True)
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True

        # 任务完成
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列为空（高分未入队）
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 0

    def test_review_low_score_enqueues(self, setup, monkeypatch):
        """低分（<0.6）入审核队列，任务仍标记完成"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]
        output_dir = setup["output_dir"]

        # mock 评分返回低分
        monkeypatch.setattr(
            worker,
            "_review_image",
            lambda image: {
                "score": 0.3,
                "issues": ["光照不一致", "边缘生硬"],
                "text": "low quality",
            },
        )

        config = SynthesisConfig(target_count=1, enable_auto_filter=True)
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True

        # 任务仍标记完成（评分不影响子任务状态）
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列有 1 条记录，含 auto_score 和 auto_issues
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 1

        item = pending[0]
        assert item.job_id == job.job_id
        assert item.task_id == subtask.task_id
        assert item.auto_score == 0.3
        assert item.auto_issues == ["光照不一致", "边缘生硬"]
        assert item.status == "pending"
        # image_path 指向输出文件
        expected_path = os.path.join(output_dir, f"{subtask.task_id}.jpg")
        assert item.image_path == expected_path

    def test_review_score_none_no_enqueue(self, setup, monkeypatch):
        """score=None（评分失败）不入审核队列，任务仍完成"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]

        # mock 评分失败（score=None）
        monkeypatch.setattr(
            worker,
            "_review_image",
            lambda image: {"score": None, "issues": [], "text": "parse failed"},
        )

        config = SynthesisConfig(target_count=1, enable_auto_filter=True)
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True

        # 任务完成
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列为空（score=None 未入队）
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 0

    def test_review_exception_does_not_fail_task(self, setup, monkeypatch):
        """评分逻辑抛异常时，任务仍完成（评分不影响子任务状态）"""
        from core.batch_job.models import SynthesisConfig
        from core.review.manual_queue import ManualReviewQueue

        worker = setup["worker"]
        db_path = worker.db_path
        manager = setup["manager"]

        # mock _review_image 抛异常（但 execute 内部 try/except 会捕获）
        # 这里直接 mock ManualReviewQueue.enqueue 抛异常，模拟入队失败
        def raise_on_enqueue(*args, **kwargs):
            raise RuntimeError("DB locked")

        monkeypatch.setattr(
            worker,
            "_review_image",
            lambda image: {"score": 0.2, "issues": ["bad"], "text": "low"},
        )
        monkeypatch.setattr(worker._review_queue, "enqueue", raise_on_enqueue)

        config = SynthesisConfig(target_count=1, enable_auto_filter=True)
        job, subtask = self._create_job_and_subtask(setup, config)

        ok = worker.execute(subtask, config)
        assert ok is True  # 评分异常不影响子任务完成

        # 任务仍标记完成
        completed = manager.list_subtasks(job.job_id, status="completed")
        assert len(completed) == 1

        # 审核队列为空（入队失败）
        queue = ManualReviewQueue(db_path)
        pending = queue.list_pending(job_id=job.job_id)
        assert len(pending) == 0

    def test_review_image_bgr_to_rgb_conversion(self, setup, monkeypatch):
        """_review_image 将 BGR 转 RGB 后传给后端"""
        import numpy as np

        worker = setup["worker"]
        captured = {}

        class FakeBackend:
            def review(self, image, question):
                captured["image"] = image
                captured["question"] = question
                return {"score": 0.9, "issues": [], "text": "ok"}

        monkeypatch.setattr(worker, "_get_qwenvl_backend", lambda: FakeBackend())

        # 构造 BGR 图像（红色：B=0, G=0, R=255）
        bgr_image = np.zeros((10, 10, 3), dtype=np.uint8)
        bgr_image[:, :, 2] = 255  # R 通道

        result = worker._review_image(bgr_image)

        # 返回评分
        assert result["score"] == 0.9
        # 传给后端的是 RGB 图像（R 通道应在 [0] 位置）
        rgb = captured["image"]
        assert rgb[0, 0, 0] == 255  # R
        assert rgb[0, 0, 1] == 0  # G
        assert rgb[0, 0, 2] == 0  # B
        # question 包含合成质量评估关键词
        assert "合成" in captured["question"]

    def test_review_image_backend_exception_returns_none(self, setup, monkeypatch):
        """_review_image 内部后端调用异常时返回 score=None"""
        import numpy as np

        worker = setup["worker"]

        class FakeBackend:
            def review(self, image, question):
                raise RuntimeError("model inference failed")

        monkeypatch.setattr(worker, "_get_qwenvl_backend", lambda: FakeBackend())

        bgr_image = np.zeros((10, 10, 3), dtype=np.uint8)
        result = worker._review_image(bgr_image)

        assert result["score"] is None
        assert result["issues"] == []
        assert "Review failed" in result["text"]
