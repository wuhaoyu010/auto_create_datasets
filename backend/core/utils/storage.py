# backend/core/utils/storage.py
import minio
import json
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