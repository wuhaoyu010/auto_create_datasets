"""
一键预设API测试
验证简化配置功能
"""
import pytest
from fastapi.testclient import TestClient
from api.main import app


client = TestClient(app)


class TestPresetAPI:
    """一键预设API测试"""

    def test_preset_api_create(self):
        """测试一键预设创建"""
        response = client.post("/api/v1/tasks/preset/变电站抽烟异常100张/")

        assert response.status_code == 200
        data = response.json()

        assert "batch_id" in data
        assert "task_ids" in data
        assert data["total_tasks"] == 100
        assert data["status"] == "pending"

    def test_preset_api_not_found(self):
        """测试预设不存在"""
        response = client.post("/api/v1/tasks/preset/不存在的预设/")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"]

    def test_preset_api_available_list(self):
        """测试可用预设列表"""
        response = client.post("/api/v1/tasks/preset/不存在的预设/")

        detail = response.json()["detail"]
        # 应包含可用预设列表
        assert "变电站抽烟异常100张" in detail


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])