# backend/tests/test_backends/test_remote_backend.py
"""
RemoteBackend 集成测试
测试HTTP调用、认证、路由等功能
"""
import pytest
import numpy as np
import base64
from unittest.mock import Mock, patch, MagicMock
from core.backends.remote_backend import RemoteBackend, AuthConfig, EndpointConfig


class TestAuthConfig:
    """认证配置测试"""

    def test_api_key_auth(self):
        """测试API Key认证"""
        auth = AuthConfig(auth_type="api_key", api_key="test-key-123")
        assert auth.auth_type == "api_key"
        assert auth.api_key == "test-key-123"

    def test_bearer_token_auth(self):
        """测试Bearer Token认证"""
        auth = AuthConfig(auth_type="bearer", bearer_token="test-token-456")
        assert auth.auth_type == "bearer"
        assert auth.bearer_token == "test-token-456"

    def test_oauth_auth(self):
        """测试OAuth认证"""
        auth = AuthConfig(
            auth_type="oauth",
            oauth_client_id="client-123",
            oauth_client_secret="secret-456",
            oauth_token_url="https://auth.example.com/token"
        )
        assert auth.auth_type == "oauth"
        assert auth.oauth_client_id == "client-123"


class TestEndpointConfig:
    """端点配置测试"""

    def test_self_hosted_endpoint(self):
        """测试自建模型服务端点"""
        endpoint = EndpointConfig(
            model_name="sam2",
            url="http://localhost:8001/segment",
            service_type="self_hosted",
            timeout=30.0
        )
        assert endpoint.model_name == "sam2"
        assert endpoint.service_type == "self_hosted"
        assert endpoint.timeout == 30.0

    def test_third_party_endpoint(self):
        """测试第三方API端点"""
        endpoint = EndpointConfig(
            model_name="gpt4v",
            url="https://api.openai.com/v1/chat/completions",
            service_type="third_party",
            provider="openai",
            timeout=60.0
        )
        assert endpoint.service_type == "third_party"
        assert endpoint.provider == "openai"


class TestRemoteBackendHTTPCalls:
    """HTTP调用测试"""

    @pytest.fixture
    def mock_endpoints(self):
        """模拟端点配置"""
        return {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted",
                timeout=30.0
            ),
            "anydoor": EndpointConfig(
                model_name="anydoor",
                url="http://localhost:8002/insert",
                service_type="self_hosted",
                timeout=30.0
            ),
            "flux": EndpointConfig(
                model_name="flux",
                url="http://localhost:8003/inpaint",
                service_type="self_hosted",
                timeout=60.0
            ),
            "lama": EndpointConfig(
                model_name="lama",
                url="http://localhost:8004/repair",
                service_type="self_hosted",
                timeout=30.0
            ),
            "qwen3vl": EndpointConfig(
                model_name="qwen3vl",
                url="http://localhost:8005/review",
                service_type="self_hosted",
                timeout=30.0
            )
        }

    @pytest.fixture
    def mock_auth(self):
        """模拟认证配置"""
        return AuthConfig(auth_type="api_key", api_key="test-api-key")

    @patch.object(RemoteBackend, '_get_client')
    def test_segment_call(self, mock_get_client, mock_endpoints, mock_auth):
        """测试分割接口调用"""
        # 模拟HTTP响应
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "mask": base64.b64encode(np.zeros((100, 100), dtype=np.uint8).tobytes()).decode('utf-8'),
            "mask_shape": [100, 100]
        }
        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(mock_endpoints, mock_auth)
        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        mask_hint = np.zeros((100, 100), dtype=np.uint8)

        result = backend.segment(image, mask_hint)
        assert result.shape == (100, 100)
        mock_client_instance.post.assert_called_once()

    @patch.object(RemoteBackend, '_get_client')
    def test_insert_call(self, mock_get_client, mock_endpoints, mock_auth):
        """测试插入接口调用"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "image": base64.b64encode(np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8).tobytes()).decode('utf-8'),
            "image_shape": [100, 100, 3],
            "mask": base64.b64encode(np.zeros((100, 100), dtype=np.uint8).tobytes()).decode('utf-8'),
            "mask_shape": [100, 100]
        }
        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(mock_endpoints, mock_auth)
        background = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        obj = np.random.randint(0, 255, (50, 50, 3), dtype=np.uint8)

        result_image, result_mask = backend.insert(background, obj, {}, {})
        assert result_image.shape == (100, 100, 3)
        assert result_mask.shape == (100, 100)
        mock_client_instance.post.assert_called_once()

    @patch.object(RemoteBackend, '_get_client')
    def test_inpaint_call(self, mock_get_client, mock_endpoints, mock_auth):
        """测试重绘接口调用"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "image": base64.b64encode(np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8).tobytes()).decode('utf-8'),
            "image_shape": [100, 100, 3]
        }
        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(mock_endpoints, mock_auth)
        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        mask = np.zeros((100, 100), dtype=np.uint8)

        result = backend.inpaint(image, mask, "test prompt")
        assert result.shape == (100, 100, 3)
        mock_client_instance.post.assert_called_once()

    @patch.object(RemoteBackend, '_get_client')
    def test_repair_call(self, mock_get_client, mock_endpoints, mock_auth):
        """测试修补接口调用"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "image": base64.b64encode(np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8).tobytes()).decode('utf-8'),
            "image_shape": [100, 100, 3]
        }
        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(mock_endpoints, mock_auth)
        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)

        result = backend.repair(image)
        assert result.shape == (100, 100, 3)
        mock_client_instance.post.assert_called_once()

    @patch.object(RemoteBackend, '_get_client')
    def test_review_call(self, mock_get_client, mock_endpoints, mock_auth):
        """测试审核接口调用"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "score": 0.85,
            "issues": []
        }
        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(mock_endpoints, mock_auth)
        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)

        result = backend.review(image, "Is this image good?")
        assert "score" in result
        assert "issues" in result
        mock_client_instance.post.assert_called_once()


class TestRemoteBackendAuth:
    """认证测试"""

    def test_api_key_in_header(self):
        """测试API Key在请求头中"""
        auth = AuthConfig(auth_type="api_key", api_key="test-key-123")
        endpoints = {}
        backend = RemoteBackend(endpoints, auth)

        headers = backend._build_headers()
        assert "X-API-Key" in headers
        assert headers["X-API-Key"] == "test-key-123"

    def test_bearer_token_in_header(self):
        """测试Bearer Token在请求头中"""
        auth = AuthConfig(auth_type="bearer", bearer_token="test-token-456")
        endpoints = {}
        backend = RemoteBackend(endpoints, auth)

        headers = backend._build_headers()
        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer test-token-456"

    @patch.object(RemoteBackend, '_get_client')
    def test_oauth_token_refresh(self, mock_get_client):
        """测试OAuth Token刷新"""
        auth = AuthConfig(
            auth_type="oauth",
            oauth_client_id="client-123",
            oauth_client_secret="secret-456",
            oauth_token_url="https://auth.example.com/token"
        )
        endpoints = {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted"
            )
        }

        # 模拟OAuth token响应
        mock_token_response = Mock()
        mock_token_response.status_code = 200
        mock_token_response.json.return_value = {
            "access_token": "oauth-access-token-789",
            "expires_in": 3600
        }

        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_token_response
        mock_get_client.return_value = mock_client_instance

        backend = RemoteBackend(endpoints, auth)
        headers = backend._build_headers()

        # 应该获取OAuth token并放入Authorization头
        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer oauth-access-token-789"


class TestRemoteBackendRouting:
    """路由测试"""

    def test_self_hosted_routing(self):
        """测试自建服务路由"""
        endpoints = {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted"
            )
        }
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        endpoint = backend._get_endpoint("sam2")
        assert endpoint.service_type == "self_hosted"
        assert endpoint.url == "http://localhost:8001/segment"

    def test_third_party_routing(self):
        """测试第三方API路由"""
        endpoints = {
            "gpt4v": EndpointConfig(
                model_name="gpt4v",
                url="https://api.openai.com/v1/chat/completions",
                service_type="third_party",
                provider="openai"
            )
        }
        auth = AuthConfig(auth_type="bearer", bearer_token="test-token")
        backend = RemoteBackend(endpoints, auth)

        endpoint = backend._get_endpoint("gpt4v")
        assert endpoint.service_type == "third_party"
        assert endpoint.provider == "openai"

    def test_model_not_found_error(self):
        """测试模型未找到错误"""
        endpoints = {}
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        with pytest.raises(ValueError, match="Model nonexistent not found"):
            backend._get_endpoint("nonexistent")


class TestRemoteBackendErrorHandling:
    """错误处理测试"""

    @patch.object(RemoteBackend, '_get_client')
    def test_timeout_error(self, mock_get_client):
        """测试超时错误"""
        import httpx
        mock_client_instance = Mock()
        mock_client_instance.post.side_effect = httpx.TimeoutException("Request timeout")
        mock_get_client.return_value = mock_client_instance

        endpoints = {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted",
                timeout=30.0
            )
        }
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        mask_hint = np.zeros((100, 100), dtype=np.uint8)

        with pytest.raises(TimeoutError, match="Request timeout"):
            backend.segment(image, mask_hint)

    @patch.object(RemoteBackend, '_get_client')
    def test_http_error(self, mock_get_client):
        """测试HTTP错误"""
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"

        mock_client_instance = Mock()
        mock_client_instance.post.return_value = mock_response
        mock_get_client.return_value = mock_client_instance

        endpoints = {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted"
            )
        }
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        mask_hint = np.zeros((100, 100), dtype=np.uint8)

        with pytest.raises(RuntimeError, match="HTTP error"):
            backend.segment(image, mask_hint)


class TestRemoteBackendLabel:
    """标注生成测试（无需远程调用）"""

    def test_label_generation(self):
        """测试标注生成（本地逻辑）"""
        endpoints = {}
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        image_meta = {
            "id": 1,
            "width": 640,
            "height": 480
        }
        objects = [
            {
                "class_id": 0,
                "bbox": [100, 100, 50, 50]
            }
        ]

        yolo_content, coco_content = backend.label(image_meta, objects)
        assert yolo_content is not None
        assert coco_content is not None


class TestRemoteBackendIntegration:
    """集成测试（需要真实服务）"""

    @pytest.mark.integration
    @pytest.mark.skip(reason="需要真实远程服务")
    def test_real_segment_service(self):
        """测试真实分割服务（需要启动sam2服务）"""
        endpoints = {
            "sam2": EndpointConfig(
                model_name="sam2",
                url="http://localhost:8001/segment",
                service_type="self_hosted"
            )
        }
        auth = AuthConfig(auth_type="api_key", api_key="test-key")
        backend = RemoteBackend(endpoints, auth)

        image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        mask_hint = np.zeros((100, 100), dtype=np.uint8)

        result = backend.segment(image, mask_hint)
        assert result.shape == (100, 100)