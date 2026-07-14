# backend/tests/test_api/test_websocket.py
import pytest
from fastapi.testclient import TestClient
from api.main import app
import json

client = TestClient(app)


def test_websocket_connection():
    """测试WebSocket连接（SubTask 11.5）"""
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

    # 连接 WebSocket
    with client.websocket_connect(f"/api/v1/ws/{task_id}") as websocket:
        # 接收消息
        messages = []
        for _ in range(10):  # 接收最多10条消息
            try:
                data = websocket.receive_json()
                messages.append(data)

                # 如果收到完成消息，停止接收
                if data.get("event") == "task_complete":
                    break

            except:
                break

        # 验证至少收到进度消息
        assert len(messages) > 0
        assert messages[0]["event"] == "task_progress"
        assert messages[0]["task_id"] == task_id
        assert "progress" in messages[0]


def test_websocket_complete_message():
    """测试WebSocket完成消息"""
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

    # 连接 WebSocket 并等待完成
    with client.websocket_connect(f"/api/v1/ws/{task_id}") as websocket:
        complete_message = None
        for _ in range(30):  # 等待最多30条消息（约15秒）
            try:
                data = websocket.receive_json()
                if data.get("event") == "task_complete":
                    complete_message = data
                    break
            except:
                break

        # 验证完成消息
        assert complete_message is not None
        assert complete_message["event"] == "task_complete"
        assert complete_message["task_id"] == task_id
        assert "result_refs" in complete_message