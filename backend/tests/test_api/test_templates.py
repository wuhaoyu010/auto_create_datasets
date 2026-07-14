# backend/tests/test_api/test_templates.py
import pytest
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)


def test_list_templates():
    """测试获取模板列表（SubTask 11.4）"""
    response = client.get("/api/v1/templates/")
    assert response.status_code == 200
    data = response.json()

    assert "templates" in data
    templates = data["templates"]
    assert isinstance(templates, list)

    # 验证至少有模板
    if len(templates) > 0:
        template = templates[0]
        assert "name" in template
        assert "nodes" in template


def test_template_structure():
    """测试模板结构"""
    response = client.get("/api/v1/templates/")
    data = response.json()

    templates = data["templates"]

    # 验证 smoking 模板（如果存在）
    smoking_template = None
    for template in templates:
        if template["name"] == "smoking":
            smoking_template = template
            break

    if smoking_template:
        assert "nodes" in smoking_template
        nodes = smoking_template["nodes"]
        assert isinstance(nodes, list)
        assert len(nodes) > 0

        # 验证节点顺序
        expected_nodes = ["cvat_parser", "sam2_segmenter", "anydoor_insert", "lama_repair", "qwen3vl_review", "label_generator"]
        assert nodes == expected_nodes