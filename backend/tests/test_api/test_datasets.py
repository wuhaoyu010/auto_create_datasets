# backend/tests/test_api/test_datasets.py
import pytest
from fastapi.testclient import TestClient
from api.main import app
import zipfile
import tempfile
import os

client = TestClient(app)


def test_import_dataset():
    """测试导入CVAT数据集（SubTask 11.3）"""
    # 创建临时 ZIP 文件（模拟CVAT数据集）
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp_file:
        with zipfile.ZipFile(tmp_file.name, 'w') as zf:
            # 添加一些模拟文件
            zf.writestr("images/image1.jpg", "mock image data")
            zf.writestr("annotations.xml", "mock annotation data")

        tmp_file_path = tmp_file.name

    try:
        # 上传 ZIP 文件
        with open(tmp_file_path, 'rb') as f:
            response = client.post(
                "/api/v1/datasets/import/",
                files={"file": ("test_dataset.zip", f, "application/zip")}
            )

        assert response.status_code == 200
        data = response.json()
        assert "import_id" in data
        assert data["status"] == "processing"
        assert len(data["import_id"]) == 36  # UUID 格式

    finally:
        os.unlink(tmp_file_path)


def test_import_dataset_invalid_file():
    """测试导入无效文件"""
    # 创建非 ZIP 文件
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp_file:
        tmp_file.write(b"not a zip file")
        tmp_file_path = tmp_file.name

    try:
        with open(tmp_file_path, 'rb') as f:
            response = client.post(
                "/api/v1/datasets/import/",
                files={"file": ("test.txt", f, "text/plain")}
            )

        assert response.status_code == 400
        assert "Only ZIP files are supported" in response.json()["detail"]

    finally:
        os.unlink(tmp_file_path)