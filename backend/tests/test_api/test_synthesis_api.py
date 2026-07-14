# backend/tests/test_api/test_synthesis_api.py
"""合成数据集平台 API 路由测试（Task 14-15）

使用 FastAPI TestClient 测试所有 synthesis 路由：
项目管理、CVAT 导入、素材管理、批量作业、人工审核、数据集导出。

测试使用临时数据库，通过覆盖 api.routers.synthesis.DB_PATH 实现。
"""
import pytest
from fastapi.testclient import TestClient


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------
@pytest.fixture
def db_path(tmp_path):
    """创建临时数据库并初始化表结构"""
    path = str(tmp_path / "test.db")
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(path)
    yield path


@pytest.fixture
def client(db_path):
    """创建 TestClient，覆盖 settings 的 DB_PATH 和 SYNTHESIS_OUTPUT_DIR"""
    from core.config import settings
    import os

    original_db_path = settings.DB_PATH
    original_output_dir = settings.SYNTHESIS_OUTPUT_DIR

    settings.DB_PATH = db_path
    parent = os.path.dirname(db_path)
    settings.SYNTHESIS_OUTPUT_DIR = (
        os.path.join(parent, "synthesis_output") if parent else "synthesis_output"
    )

    from api.main import app
    c = TestClient(app)

    yield c

    settings.DB_PATH = original_db_path
    settings.SYNTHESIS_OUTPUT_DIR = original_output_dir


# ----------------------------------------------------------------------
# 辅助函数
# ----------------------------------------------------------------------
def _create_project(client, name="test_project"):
    """通过 API 创建项目，返回 project_id"""
    resp = client.post("/api/v1/synthesis/projects/", json={
        "name": name,
        "class_schema": [
            {"class_name": "smoke", "annotation_type": "box", "color": "#FF0000"},
            {"class_name": "fire", "annotation_type": "box", "color": "#00FF00"},
        ],
    })
    assert resp.status_code == 200, resp.text
    return resp.json()["project_id"]


def _setup_project_with_assets(client, db_path, num_defects=5, num_backgrounds=3):
    """创建项目并通过 Store 直接插入缺陷和背景图，返回 (project_id, defect_ids, bg_ids)"""
    project_id = _create_project(client)

    from core.asset_library.defect_store import DefectStore
    from core.asset_library.background_store import BackgroundStore

    ds = DefectStore(db_path)
    defect_ids = []
    for i in range(num_defects):
        d = ds.add(project_id, "smoke", annotation_type="box", width=30, height=30)
        defect_ids.append(d.defect_id)

    bs = BackgroundStore(db_path)
    bg_ids = []
    for i in range(num_backgrounds):
        b = bs.add(project_id, f"/fake/path/bg_{i}.jpg", width=200, height=200)
        bg_ids.append(b.bg_id)

    return project_id, defect_ids, bg_ids


def _create_job(client, project_id, target_count=3):
    """通过 API 创建作业，返回 job_id"""
    resp = client.post("/api/v1/synthesis/jobs/", json={
        "project_id": project_id,
        "config": {
            "target_count": target_count,
            "multi_defect": False,
            "max_defects_per_image": 1,
            "aug_preset": "random",
            "enable_review": False,
            "enable_auto_filter": False,
            "export_formats": ["yolo"],
        },
    })
    assert resp.status_code == 200, resp.text
    return resp.json()["job_id"]


# ======================================================================
# 项目管理测试
# ======================================================================
class TestProjectRoutes:
    """项目管理路由测试"""

    def test_create_project(self, client):
        """POST 创建项目，验证返回 200 和字段"""
        resp = client.post("/api/v1/synthesis/projects/", json={
            "name": "my_project",
            "class_schema": [
                {"class_name": "smoke", "annotation_type": "box", "color": "#FF0000"},
            ],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "project_id" in data
        assert data["name"] == "my_project"
        assert data["status"] == "active"
        assert len(data["class_schema"]) == 1
        assert data["class_schema"][0]["class_name"] == "smoke"
        assert data["class_schema"][0]["annotation_type"] == "box"
        assert data["class_schema"][0]["color"] == "#FF0000"
        assert data["created_at"] is not None

    def test_list_projects(self, client):
        """创建后 GET 列表"""
        _create_project(client, name="proj_a")
        _create_project(client, name="proj_b")

        resp = client.get("/api/v1/synthesis/projects/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        names = [p["name"] for p in data]
        assert "proj_a" in names
        assert "proj_b" in names

    def test_list_projects_with_status_filter(self, client):
        """按 status 过滤项目列表"""
        pid = _create_project(client, name="active_proj")
        _create_project(client, name="archived_proj")

        # 将第一个项目归档
        client.patch(f"/api/v1/synthesis/projects/{pid}/status", json={"status": "archived"})

        resp = client.get("/api/v1/synthesis/projects/?status=active")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "archived_proj"

    def test_get_project(self, client):
        """GET 单个项目项目"""
        project_id = _create_project(client, name="single_proj")

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == project_id
        assert data["name"] == "single_proj"

    def test_get_project_not_found(self, client):
        """获取不存在的项目返回 404"""
        resp = client.get("/api/v1/synthesis/projects/nonexistent_id")
        assert resp.status_code == 404
        assert "Project not found" in resp.json()["detail"]

    def test_update_project_status(self, client):
        """PATCH 更新项目状态"""
        project_id = _create_project(client)

        resp = client.patch(f"/api/v1/synthesis/projects/{project_id}/status", json={
            "status": "archived",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "archived"

        # 验证状态已更新
        resp = client.get(f"/api/v1/synthesis/projects/{project_id}")
        assert resp.json()["status"] == "archived"

    def test_delete_project(self, client):
        """DELETE 后再 GET 返回 404"""
        project_id = _create_project(client)

        resp = client.delete(f"/api/v1/synthesis/projects/{project_id}")
        assert resp.status_code == 200
        assert resp.json()["deleted"] is True

        # 再次 GET 应返回 404
        resp = client.get(f"/api/v1/synthesis/projects/{project_id}")
        assert resp.status_code == 404


# ======================================================================
# 素材管理测试
# ======================================================================
class TestAssetRoutes:
    """素材管理路由测试"""

    def test_list_defects(self, client, db_path):
        """GET 缺陷列表"""
        project_id, defect_ids, _ = _setup_project_with_assets(client, db_path)

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/defects")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 5
        assert all(d["project_id"] == project_id for d in data)
        assert all(d["class_name"] == "smoke" for d in data)

    def test_list_defects_by_class(self, client, db_path):
        """按 class_name 过滤缺陷列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/defects?class_name=smoke")
        assert resp.status_code == 200
        assert len(resp.json()) == 5

        # 不存在的类别返回空列表
        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/defects?class_name=nonexistent")
        assert resp.status_code == 200
        assert len(resp.json()) == 0

    def test_list_backgrounds(self, client, db_path):
        """GET 背景图列表"""
        project_id, _, bg_ids = _setup_project_with_assets(client, db_path)

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/backgrounds")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        assert all(b["project_id"] == project_id for b in data)

    def test_get_stats(self, client, db_path):
        """GET 统计信息"""
        project_id, defect_ids, bg_ids = _setup_project_with_assets(
            client, db_path, num_defects=5, num_backgrounds=3
        )

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == project_id
        assert data["defect_count"] == 5
        assert data["background_count"] == 3
        assert data["job_count"] == 0
        assert "smoke" in data["defects_by_class"]
        assert data["defects_by_class"]["smoke"] == 5

    def test_upload_background(self, client, db_path):
        """POST 上传背景图"""
        project_id = _create_project(client)

        # 模拟文件上传
        resp = client.post(
            f"/api/v1/synthesis/projects/{project_id}/backgrounds/upload",
            files={"file": ("test_bg.png", b"\x89PNG\r\n\x1a\nfake_image_data", "image/png")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == project_id
        assert data["source"] == "manual_upload"
        assert "image_path" in data
        assert "test_bg.png" in data["image_path"]


# ======================================================================
# 批量作业测试
# ======================================================================
class TestJobRoutes:
    """批量作业路由测试"""

    def test_create_job(self, client, db_path):
        """POST 创建作业"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)

        resp = client.post("/api/v1/synthesis/jobs/", json={
            "project_id": project_id,
            "config": {
                "target_count": 3,
                "multi_defect": False,
                "max_defects_per_image": 1,
                "aug_preset": "random",
                "enable_review": False,
                "enable_auto_filter": False,
                "export_formats": ["yolo"],
            },
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "job_id" in data
        assert data["project_id"] == project_id
        assert data["total_tasks"] == 3
        assert data["pending"] == 3
        assert data["completed"] == 0
        assert data["status"] == "pending"

    def test_create_job_no_assets(self, client):
        """没有缺陷和背景图时创建作业返回 400"""
        project_id = _create_project(client)

        resp = client.post("/api/v1/synthesis/jobs/", json={
            "project_id": project_id,
            "config": {"target_count": 3},
        })
        assert resp.status_code == 400

    def test_list_jobs(self, client, db_path):
        """GET 作业列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        _create_job(client, project_id, target_count=2)
        _create_job(client, project_id, target_count=3)

        resp = client.get("/api/v1/synthesis/jobs/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    def test_list_jobs_by_project(self, client, db_path):
        """按 project_id 过滤作业列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        _create_job(client, project_id, target_count=2)

        resp = client.get(f"/api/v1/synthesis/jobs/?project_id={project_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["project_id"] == project_id

    def test_get_job(self, client, db_path):
        """GET 单个作业"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["job_id"] == job_id
        assert data["total_tasks"] == 2

    def test_get_job_not_found(self, client):
        """获取不存在的作业返回 404"""
        resp = client.get("/api/v1/synthesis/jobs/nonexistent_job")
        assert resp.status_code == 404

    def test_get_job_progress(self, client, db_path):
        """GET 作业进度"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=3)

        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}/progress")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert data["pending"] == 3
        assert data["completed"] == 0
        assert data["status"] == "pending"

    def test_list_subtasks(self, client, db_path):
        """GET 子任务列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=3)

        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}/tasks")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        assert all(s["job_id"] == job_id for s in data)
        assert all(s["status"] == "pending" for s in data)

    def test_list_subtasks_by_status(self, client, db_path):
        """按 status 过滤子任务列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=3)

        # 手动完成一个子任务
        from core.batch_job.manager import BatchJobManager
        jm = BatchJobManager(db_path)
        subtasks = jm.list_subtasks(job_id)
        jm.update_subtask_status(subtasks[0].task_id, status="completed", result_path="/fake.jpg")

        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}/tasks?status=completed")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["status"] == "completed"

    def test_pause_resume_job(self, client, db_path):
        """POST 暂停和恢复作业"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        # 暂停
        resp = client.post(f"/api/v1/synthesis/jobs/{job_id}/pause")
        assert resp.status_code == 200
        assert resp.json()["status"] == "paused"

        # 验证状态
        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}")
        assert resp.json()["status"] == "paused"

        # 恢复
        resp = client.post(f"/api/v1/synthesis/jobs/{job_id}/resume")
        assert resp.status_code == 200
        assert resp.json()["status"] == "running"

        # 验证状态
        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}")
        assert resp.json()["status"] == "running"

    def test_run_job(self, client, db_path):
        """POST 异步运行作业（target_count=2，验证最终状态）"""
        pytest.importorskip("cv2")
        pytest.importorskip("numpy")

        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        # 启动异步作业
        resp = client.post(f"/api/v1/synthesis/jobs/{job_id}/run")
        assert resp.status_code == 200
        data = resp.json()
        assert data["job_id"] == job_id
        assert data["status"] == "running"

        # 轮询运行状态直到完成（TestClient 中 BackgroundTasks 同步执行，
        # 返回时已完成，但保险起见仍做轮询）
        import time
        for _ in range(60):
            resp = client.get(f"/api/v1/synthesis/jobs/{job_id}/run-status")
            assert resp.status_code == 200
            if not resp.json()["is_running"]:
                break
            time.sleep(0.5)

        # 验证作业状态已更新
        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}")
        assert resp.json()["status"] == "completed"
        assert resp.json()["completed"] == 2


# ======================================================================
# 审核路由测试
# ======================================================================
class TestReviewRoutes:
    """人工审核路由测试"""

    def test_list_pending_review_empty(self, client, db_path):
        """GET 待审核列表（空）"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        resp = client.get(f"/api/v1/synthesis/jobs/{job_id}/review/pending")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_approve_review(self, client, db_path):
        """POST 通过审核"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=1)

        # 手动入队一个审核项
        from core.batch_job.manager import BatchJobManager
        from core.review.manual_queue import ManualReviewQueue
        jm = BatchJobManager(db_path)
        subtask = jm.list_subtasks(job_id)[0]
        rq = ManualReviewQueue(db_path)
        item = rq.enqueue(
            job_id=job_id,
            task_id=subtask.task_id,
            image_path="/fake/result.jpg",
            annotations=[{"class_name": "smoke", "bbox": [10, 20, 30, 40]}],
        )

        # 通过审核
        resp = client.post(f"/api/v1/synthesis/review/{item.item_id}/approve", json={
            "reviewer": "tester",
            "comment": "looks good",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

    def test_reject_review(self, client, db_path):
        """POST 拒绝审核"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=1)

        from core.batch_job.manager import BatchJobManager
        from core.review.manual_queue import ManualReviewQueue
        jm = BatchJobManager(db_path)
        subtask = jm.list_subtasks(job_id)[0]
        rq = ManualReviewQueue(db_path)
        item = rq.enqueue(
            job_id=job_id,
            task_id=subtask.task_id,
            image_path="/fake/result.jpg",
            annotations=[],
        )

        resp = client.post(f"/api/v1/synthesis/review/{item.item_id}/reject", json={
            "reviewer": "tester",
            "comment": "bad quality",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_approve_not_found(self, client):
        """审核不存在的项返回 404"""
        resp = client.post("/api/v1/synthesis/review/nonexistent/approve", json={})
        assert resp.status_code == 404


# ======================================================================
# 导出路由测试
# ======================================================================
class TestExportRoutes:
    """数据集导出路由测试"""

    def test_export(self, client, db_path):
        """POST 导出数据集（YOLO 格式）"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        # 手动完成子任务（避免依赖 cv2）
        from core.batch_job.manager import BatchJobManager
        jm = BatchJobManager(db_path)
        subtasks = jm.list_subtasks(job_id)
        for st in subtasks:
            jm.update_subtask_status(
                task_id=st.task_id,
                status="completed",
                result_path=f"/fake/path/{st.task_id}.jpg",
                annotations=[{"class_name": "smoke", "bbox": [10, 20, 50, 60]}],
            )

        resp = client.post("/api/v1/synthesis/export/", json={
            "project_id": project_id,
            "job_id": job_id,
            "formats": ["yolo"],
            "split_config": {"train": 0.7, "val": 0.2, "test": 0.1},
            "version_tag": "v1.0",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["version_tag"] == "v1.0"
        assert "yolo" in data["formats"]
        assert data["total_images"] == 2
        assert "output_dir" in data
        assert "split" in data
        # 划分总数等于完成子任务数
        total_split = data["split"]["train"] + data["split"]["val"] + data["split"]["test"]
        assert total_split == 2

    def test_export_no_completed_tasks(self, client, db_path):
        """没有完成的子任务时导出返回 400"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)
        job_id = _create_job(client, project_id, target_count=2)

        resp = client.post("/api/v1/synthesis/export/", json={
            "project_id": project_id,
            "job_id": job_id,
            "formats": ["yolo"],
        })
        assert resp.status_code == 400

    def test_list_versions(self, client, db_path):
        """GET 版本列表"""
        project_id, _, _ = _setup_project_with_assets(client, db_path)

        # 手动创建版本
        from core.project.manager import ProjectManager
        pm = ProjectManager(db_path)
        pm.create_version(
            project_id=project_id,
            version_tag="v1.0",
            total_images=100,
            split_config={"train": 0.7, "val": 0.2, "test": 0.1},
            export_formats=["yolo"],
        )

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/versions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["version_tag"] == "v1.0"
        assert data[0]["total_images"] == 100
        assert data[0]["project_id"] == project_id

    def test_list_versions_empty(self, client, db_path):
        """没有版本时返回空列表"""
        project_id = _create_project(client)

        resp = client.get(f"/api/v1/synthesis/projects/{project_id}/versions")
        assert resp.status_code == 200
        assert resp.json() == []


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
