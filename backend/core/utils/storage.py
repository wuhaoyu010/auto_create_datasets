# backend/core/utils/storage.py
import minio
import json
import io
from typing import Dict, Any

class MinIOStorage:
    """MinIO 操作封装"""
    
    def __init__(self, endpoint: str, access_key: str, secret_key: str):
        self.client = minio.Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        
    def save_context(self, task_id: str, version: int, context_dict: Dict[str, Any]) -> str:
        """保存 Context 版本快照"""
        bucket = "contexts"
        object_name = f"{task_id}/version_{version}.json"
        
        data = json.dumps(context_dict).encode("utf-8")
        self.client.put_object(bucket, object_name, data, len(data))
        
        return f"minio://{bucket}/{object_name}"
    
    def load_context(self, ref: str) -> Dict[str, Any]:
        """加载 Context 快照"""
        # 解析 minio://contexts/task_id/version_X.json
        parts = ref.replace("minio://", "").split("/")
        bucket = parts[0]
        object_name = "/".join(parts[1:])
        
        response = self.client.get_object(bucket, object_name)
        data = response.read().decode("utf-8")
        return json.loads(data)

    def save_image(self, bucket: str, object_name: str, image_data: bytes) -> str:
        """保存图片到 MinIO"""
        self.client.put_object(bucket, object_name, io.BytesIO(image_data), len(image_data))
        return f"minio://{bucket}/{object_name}"

    def load_image(self, ref: str) -> bytes:
        """加载图片"""
        parts = ref.replace("minio://", "").split("/")
        bucket = parts[0]
        object_name = "/".join(parts[1:])
        
        response = self.client.get_object(bucket, object_name)
        return response.read()

    def save_annotation(self, task_id: str, annotation_type: str, content: str) -> str:
        """保存标注文件到 MinIO

        Args:
            task_id: 任务 ID
            annotation_type: 标注类型（"yolo" 或 "coco"）
            content: 标注内容（字符串格式）

        Returns:
            MinIO 引用路径
        """
        bucket = "results"
        object_name = f"{task_id}/{annotation_type}.txt" if annotation_type == "yolo" else f"{task_id}/{annotation_type}.json"

        data = content.encode("utf-8")
        self.client.put_object(bucket, object_name, data, len(data))

        return f"minio://{bucket}/{object_name}"

    def load_annotation(self, ref: str) -> str:
        """加载标注文件

        Args:
            ref: MinIO 引用路径

        Returns:
            标注内容（字符串格式）
        """
        parts = ref.replace("minio://", "").split("/")
        bucket = parts[0]
        object_name = "/".join(parts[1:])

        response = self.client.get_object(bucket, object_name)
        return response.read().decode("utf-8")