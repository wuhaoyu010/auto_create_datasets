# backend/core/backends/remote_backend.py
"""
远程模型服务后端（阶段二完善）
支持HTTP调用、多种认证方式、自建服务+第三方API路由
"""
import httpx
import numpy as np
import json
import base64
from typing import Tuple, Dict, Any, Optional
from dataclasses import dataclass
from .base import ModelBackend


@dataclass
class AuthConfig:
    """认证配置"""
    auth_type: str = "none"  # none, api_key, bearer, oauth
    api_key: Optional[str] = None
    bearer_token: Optional[str] = None
    oauth_client_id: Optional[str] = None
    oauth_client_secret: Optional[str] = None
    oauth_token_url: Optional[str] = None
    oauth_access_token: Optional[str] = None  # 缓存的token
    oauth_token_expires_at: Optional[float] = None  # token过期时间


@dataclass
class EndpointConfig:
    """端点配置"""
    model_name: str
    url: str
    service_type: str = "self_hosted"  # self_hosted, third_party
    provider: Optional[str] = None  # openai, anthropic等
    timeout: float = 30.0
    retry_attempts: int = 3
    retry_backoff: float = 1.0


class RemoteBackend(ModelBackend):
    """远程模型服务后端"""

    def __init__(self, endpoints: Dict[str, EndpointConfig], auth: AuthConfig):
        """
        初始化远程后端
        
        Args:
            endpoints: 模型端点配置字典 {model_name: EndpointConfig}
            auth: 认证配置
        """
        self.endpoints = endpoints
        self.auth = auth
        self._client = None  # httpx客户端缓存

    def _get_client(self) -> httpx.Client:
        """获取HTTP客户端"""
        if self._client is None:
            self._client = httpx.Client(timeout=httpx.Timeout(30.0))
        return self._client

    def _get_endpoint(self, model_name: str) -> EndpointConfig:
        """
        获取模型端点配置
        
        Args:
            model_name: 模型名称
            
        Returns:
            EndpointConfig
            
        Raises:
            ValueError: 模型未找到
        """
        endpoint = self.endpoints.get(model_name)
        if endpoint is None:
            raise ValueError(f"Model {model_name} not found in endpoints configuration")
        return endpoint

    def _build_headers(self) -> Dict[str, str]:
        """
        构建HTTP请求头（根据认证配置）
        
        Returns:
            请求头字典
        """
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        # API Key认证
        if self.auth.auth_type == "api_key" and self.auth.api_key:
            headers["X-API-Key"] = self.auth.api_key

        # Bearer Token认证
        elif self.auth.auth_type == "bearer" and self.auth.bearer_token:
            headers["Authorization"] = f"Bearer {self.auth.bearer_token}"

        # OAuth认证
        elif self.auth.auth_type == "oauth":
            token = self._get_oauth_token()
            headers["Authorization"] = f"Bearer {token}"

        return headers

    def _get_oauth_token(self) -> str:
        """
        获取OAuth访问令牌（自动刷新）
        
        Returns:
            OAuth访问令牌
        """
        import time

        # 检查缓存的token是否有效
        if self.auth.oauth_access_token and self.auth.oauth_token_expires_at:
            if time.time() < self.auth.oauth_token_expires_at - 60:  # 提前1分钟刷新
                return self.auth.oauth_access_token

        # 刷新token
        if not self.auth.oauth_token_url:
            raise ValueError("OAuth token URL not configured")

        client = self._get_client()
        response = client.post(
            self.auth.oauth_token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self.auth.oauth_client_id,
                "client_secret": self.auth.oauth_client_secret
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )

        if response.status_code != 200:
            raise RuntimeError(f"OAuth token request failed: {response.text}")

        token_data = response.json()
        self.auth.oauth_access_token = token_data["access_token"]
        self.auth.oauth_token_expires_at = time.time() + token_data.get("expires_in", 3600)

        return self.auth.oauth_access_token

    def _encode_image(self, image: np.ndarray) -> str:
        """
        将numpy数组编码为base64字符串
        
        Args:
            image: numpy数组
            
        Returns:
            base64编码字符串
        """
        # 转换为bytes
        image_bytes = image.tobytes()
        # base64编码
        encoded = base64.b64encode(image_bytes).decode('utf-8')
        return encoded

    def _decode_image(self, encoded: str, shape: tuple) -> np.ndarray:
        """
        从base64字符串解码为numpy数组
        
        Args:
            encoded: base64编码字符串
            shape: 数组形状
            
        Returns:
            numpy数组
        """
        # base64解码
        image_bytes = base64.b64decode(encoded)
        # 转换为numpy数组
        image = np.frombuffer(image_bytes, dtype=np.uint8).reshape(shape)
        return image

    def _call_endpoint(
        self,
        model_name: str,
        payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        调用远程端点（统一接口封装）
        
        Args:
            model_name: 模型名称
            payload: 请求数据
            
        Returns:
            响应数据
            
        Raises:
            TimeoutError: 请求超时
            RuntimeError: HTTP错误
        """
        endpoint = self._get_endpoint(model_name)
        headers = self._build_headers()

        client = self._get_client()

        try:
            response = client.post(
                endpoint.url,
                json=payload,
                headers=headers,
                timeout=endpoint.timeout
            )

            # 检查HTTP状态
            if response.status_code != 200:
                raise RuntimeError(
                    f"HTTP error {response.status_code}: {response.text}"
                )

            return response.json()

        except httpx.TimeoutException:
            raise TimeoutError(f"Request timeout for model {model_name}")
        except httpx.HTTPError as e:
            raise RuntimeError(f"HTTP error: {str(e)}")

    def segment(self, image: np.ndarray, mask_hint: np.ndarray) -> np.ndarray:
        """
        精细分割
        
        Args:
            image: 输入图像
            mask_hint: 分割提示
            
        Returns:
            refined_mask: 精细分割结果
        """
        # 编码图像
        image_encoded = self._encode_image(image)
        mask_hint_encoded = self._encode_image(mask_hint)

        # 构建请求payload
        payload = {
            "image": image_encoded,
            "image_shape": image.shape,
            "mask_hint": mask_hint_encoded,
            "mask_shape": mask_hint.shape
        }

        # 调用远程端点
        response = self._call_endpoint("sam2", payload)

        # 解码响应
        mask_encoded = response["mask"]
        mask_shape = tuple(response["mask_shape"])
        mask = self._decode_image(mask_encoded, mask_shape)

        return mask

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        对象插入
        
        Args:
            background: 背景图像
            object: 插入对象图像
            placement: 插入位置配置
            config: 其他配置
            
        Returns:
            (composed_image, composed_mask): 合成图像和合成mask
        """
        # 编码图像
        background_encoded = self._encode_image(background)
        object_encoded = self._encode_image(object)

        # 构建请求payload
        payload = {
            "background": background_encoded,
            "background_shape": background.shape,
            "object": object_encoded,
            "object_shape": object.shape,
            "placement": placement,
            "config": config
        }

        # 调用远程端点
        response = self._call_endpoint("anydoor", payload)

        # 解码响应
        image_encoded = response["image"]
        image_shape = tuple(response["image_shape"])
        composed_image = self._decode_image(image_encoded, image_shape)

        mask_encoded = response["mask"]
        mask_shape = tuple(response["mask_shape"])
        composed_mask = self._decode_image(mask_encoded, mask_shape)

        return composed_image, composed_mask

    def inpaint(
        self,
        image: np.ndarray,
        mask: np.ndarray,
        prompt: str
    ) -> np.ndarray:
        """
        局部重绘
        
        Args:
            image: 输入图像
            mask: 重绘区域mask
            prompt: 重绘提示
            
        Returns:
            inpainted_image: 重绘后的图像
        """
        # 编码图像
        image_encoded = self._encode_image(image)
        mask_encoded = self._encode_image(mask)

        # 构建请求payload
        payload = {
            "image": image_encoded,
            "image_shape": image.shape,
            "mask": mask_encoded,
            "mask_shape": mask.shape,
            "prompt": prompt
        }

        # 调用远程端点
        response = self._call_endpoint("flux", payload)

        # 解码响应
        inpainted_encoded = response["image"]
        inpainted_shape = tuple(response["image_shape"])
        inpainted_image = self._decode_image(inpainted_encoded, inpainted_shape)

        return inpainted_image

    def repair(self, image: np.ndarray) -> np.ndarray:
        """
        边缘修补
        
        Args:
            image: 输入图像
            
        Returns:
            repaired_image: 修补后的图像
        """
        # 编码图像
        image_encoded = self._encode_image(image)

        # 构建请求payload
        payload = {
            "image": image_encoded,
            "image_shape": image.shape
        }

        # 调用远程端点
        response = self._call_endpoint("lama", payload)

        # 解码响应
        repaired_encoded = response["image"]
        repaired_shape = tuple(response["image_shape"])
        repaired_image = self._decode_image(repaired_encoded, repaired_shape)

        return repaired_image

    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        """
        审核
        
        Args:
            image: 输入图像
            question: 审核问题
            
        Returns:
            {"score": float, "issues": list}: 审核结果
        """
        # 编码图像
        image_encoded = self._encode_image(image)

        # 构建请求payload
        payload = {
            "image": image_encoded,
            "image_shape": image.shape,
            "question": question
        }

        # 调用远程端点
        response = self._call_endpoint("qwen3vl", payload)

        # 直接返回响应（审核结果已经是字典格式）
        return {
            "score": response.get("score", 0.0),
            "issues": response.get("issues", [])
        }

    def label(
        self,
        image_meta: Dict[str, Any],
        objects: list
    ) -> Tuple[str, str]:
        """
        标注生成（本地逻辑，无需远程调用）
        
        Args:
            image_meta: 图像元数据
            objects: 对象列表
            
        Returns:
            (yolo_txt_content, coco_json_content): YOLO和COCO标注
        """
        return self._generate_yolo_coco(image_meta, objects)

    def _generate_yolo_coco(self, image_meta: Dict, objects: list) -> Tuple[str, str]:
        """
        生成 YOLO + COCO 标注（纯逻辑）
        
        Args:
            image_meta: 图像元数据
            objects: 对象列表
            
        Returns:
            (yolo_txt, coco_json): 标注内容
        """
        yolo_lines = []
        coco_annotations = []

        for obj in objects:
            # YOLO 格式
            x_center = obj["bbox"][0] + obj["bbox"][2] / 2
            y_center = obj["bbox"][1] + obj["bbox"][3] / 2
            yolo_line = f"{obj['class_id']} {x_center/image_meta['width']} {y_center/image_meta['height']} {obj['bbox'][2]/image_meta['width']} {obj['bbox'][3]/image_meta['height']}"
            yolo_lines.append(yolo_line)

            # COCO 格式
            coco_annotations.append({
                "id": len(coco_annotations) + 1,
                "image_id": image_meta["id"],
                "category_id": obj["class_id"],
                "bbox": obj["bbox"],
                "area": obj["bbox"][2] * obj["bbox"][3],
                "segmentation": [],  # 不包含 mask segmentation
                "iscrowd": 0
            })

        yolo_content = "\n".join(yolo_lines)
        coco_content = {
            "images": [image_meta],
            "annotations": coco_annotations,
            "categories": [{"id": i, "name": name} for i, name in enumerate(["smoking", "smoke", "phone", "safety_hat", "fire", "leak"])]
        }

        return yolo_content, json.dumps(coco_content)

    def close(self):
        """关闭HTTP客户端"""
        if self._client:
            self._client.close()
            self._client = None