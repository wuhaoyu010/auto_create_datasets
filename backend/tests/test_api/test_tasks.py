# backend/tests/test_api/test_tasks.py
import pytest
from fastapi.testclient import TestClient
from api.main import app
import time

client = TestClient(app)


def test_create_task():
    """测试创建任务（SubTask 11.1）"""
    response = client.post(
        "/api/v1/tasks/",
        json={
            "template_name": "smoking",
            "background_ref": "minio://backgrounds/bg1.png",
            "object_refs": ["minio://objects/obj1.png"],
            "config": {"review_threshold": 0.75}
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert "task_id" in data
    assert data["status"] == "pending"
    assert len(data["task_id"]) == 36  # UUID 格式


def test_get_task_status():
    """测试查询任务状态（SubTask 11.2）"""
    # 先创建任务
    create_response = client.post(
        "/api/v1/tasks/",
        json={
            "template_name": "smoking",
            "background_ref": "minio://backgrounds/bg1.png",
            "object_refs": ["minio://objects/obj1.png"]
        }
    )

    task_id = create_response.json()["task_id"]

    # 查询状态
    response = client.get(f"/api/v1/tasks/{task_id}/")
    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == task_id
    assert "status" in data
    assert "progress" in data


def test_get_task_status_not_found():
    """测试查询不存在任务"""
    response = client.get("/api/v1/tasks/nonexistent_task_id/")
    assert response.status_code == 404


def test_task_execution_progress():
    """测试任务执行进度"""
    # 创建任务
    create_response = client.post(
        "/api/v1/tasks/",
        json={
            "template_name": "smoking",
            "background_ref": "minio://backgrounds/bg1.png",
            "object_refs": ["minio://objects/obj1.png"]
        }
    )

    task_id = create_response.json()["task_id"]

    # 等待任务执行（后台任务需要时间）
    time.sleep(2)

    # 查询进度
    response = client.get(f"/api/v1/tasks/{task_id}/")
    data = response.json()

    # 验证进度
    assert "progress" in data
    progress = data["progress"]
    assert "nodes_run" in progress
    assert len(progress["nodes_run"]) > 0  # 应该有节点执行


def test_task_completion():
    """测试任务完成"""
    # 创建任务
    create_response = client.post(
        "/api/v1/tasks/",
        json={
            "template_name": "smoking",
            "background_ref": "minio://backgrounds/bg1.png",
            "object_refs": ["minio://objects/obj1.png"]
        }
    )

    task_id = create_response.json()["task_id"]

    # 等待任务完成（6个节点，每个1秒 + 额外缓冲时间）
    time.sleep(10)

    # 查询最终状态
    response = client.get(f"/api/v1/tasks/{task_id}/")
    data = response.json()

    # 验证完成状态
    assert data["status"] == "completed"
    assert "result_refs" in data
    assert "yolo" in data["result_refs"]
    assert "coco" in data["result_refs"]
    assert "image" in data["result_refs"]