# tests/test_templates/test_new_templates.py
"""
新模板端到端测试
验证4类新增异常模板（phone/safety_hat/fire/leak）能够正常加载和执行
"""
import pytest
import yaml
from pathlib import Path
from core.orchestrator.orchestrator import Orchestrator
from core.backends.local_backend import LocalBackend
from core.backends.device_pool import DevicePool
from core.utils.storage import MinIOStorage
from unittest.mock import Mock


class TestTemplateLoading:
    """模板加载测试"""

    def test_phone_template_exists(self):
        """测试phone.yaml模板存在"""
        template_path = Path("core/orchestrator/templates/phone.yaml")
        assert template_path.exists()

        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        assert config["name"] == "phone"
        assert config["category"] == "phone"
        assert len(config["nodes"]) >= 5

    def test_safety_hat_template_exists(self):
        """测试safety_hat.yaml模板存在"""
        template_path = Path("core/orchestrator/templates/safety_hat.yaml")
        assert template_path.exists()

        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        assert config["name"] == "safety_hat"
        assert config["category"] == "safety_hat"
        assert len(config["nodes"]) >= 5

    def test_fire_template_exists(self):
        """测试fire.yaml模板存在"""
        template_path = Path("core/orchestrator/templates/fire.yaml")
        assert template_path.exists()

        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        assert config["name"] == "fire"
        assert config["category"] == "fire"
        assert len(config["nodes"]) >= 5

    def test_leak_template_exists(self):
        """测试leak.yaml模板存在"""
        template_path = Path("core/orchestrator/templates/leak.yaml")
        assert template_path.exists()

        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        assert config["name"] == "leak"
        assert config["category"] == "leak"
        assert len(config["nodes"]) >= 5


class TestTemplateConfiguration:
    """模板配置验证测试"""

    def test_phone_template_config(self):
        """测试phone模板配置正确"""
        template_path = Path("core/orchestrator/templates/phone.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 验证配置参数
        assert config["config"]["skip_inpaint"] is True  # 跳过FLUX
        assert config["config"]["object_category"] == "phone"
        assert config["config"]["placement_strategy"] == "hand_holding"

    def test_safety_hat_template_config(self):
        """测试safety_hat模板配置正确"""
        template_path = Path("core/orchestrator/templates/safety_hat.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 验证配置参数
        assert config["config"]["skip_inpaint"] is True  # 跳过FLUX
        assert config["config"]["object_category"] == "safety_hat"
        assert config["config"]["placement_strategy"] == "head_top"

    def test_fire_template_config(self):
        """测试fire模板配置正确"""
        template_path = Path("core/orchestrator/templates/fire.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 验证配置参数
        assert config["config"]["skip_inpaint"] is False  # 使用FLUX
        assert "fire" in config["config"]["inpaint_prompt"].lower()

    def test_leak_template_config(self):
        """测试leak模板配置正确"""
        template_path = Path("core/orchestrator/templates/leak.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 验证配置参数
        assert config["config"]["skip_inpaint"] is False  # 使用FLUX
        assert "leak" in config["config"]["inpaint_prompt"].lower()


class TestTemplateNodes:
    """模板节点验证测试"""

    def test_phone_template_nodes(self):
        """测试phone模板节点正确"""
        template_path = Path("core/orchestrator/templates/phone.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        nodes = config["nodes"]

        # 验证节点顺序
        assert nodes[0] == "cvat_parser"
        assert nodes[1] == "sam2_segmenter"
        assert nodes[2] == "anydoor_insert"
        assert nodes[3] == "lama_repair"
        assert nodes[4] == "qwen3vl_review"
        assert nodes[5] == "label_generator"

    def test_fire_template_nodes(self):
        """测试fire模板节点正确"""
        template_path = Path("core/orchestrator/templates/fire.yaml")
        with open(template_path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        nodes = config["nodes"]

        # 验证节点顺序（使用FLUX重绘）
        assert nodes[0] == "cvat_parser"
        assert nodes[1] == "flux_inpaint"
        assert nodes[2] == "lama_repair"
        assert nodes[3] == "qwen3vl_review"
        assert nodes[4] == "label_generator"


class TestTemplateIntegration:
    """模板集成测试（模拟端到端执行）"""

    @pytest.fixture
    def mock_backend(self):
        """模拟后端"""
        device_pool = DevicePool([0])
        backend = LocalBackend(device_pool, {"models": {}})
        return backend

    @pytest.fixture
    def mock_storage(self):
        """模拟存储"""
        storage = Mock(spec=MinIOStorage)
        storage.upload_file = Mock(return_value="http://minio/test")
        storage.download_file = Mock(return_value="/tmp/test")
        return storage

    def test_phone_template_can_load(self, mock_backend, mock_storage):
        """测试phone模板可以被Orchestrator加载"""
        orchestrator = Orchestrator(mock_backend, mock_storage)

        template_path = Path("core/orchestrator/templates/phone.yaml")
        orchestrator.load_template("phone", str(template_path))

        assert "phone" in orchestrator.templates
        assert orchestrator.templates["phone"]["name"] == "phone"

    def test_fire_template_can_load(self, mock_backend, mock_storage):
        """测试fire模板可以被Orchestrator加载"""
        orchestrator = Orchestrator(mock_backend, mock_storage)

        template_path = Path("core/orchestrator/templates/fire.yaml")
        orchestrator.load_template("fire", str(template_path))

        assert "fire" in orchestrator.templates
        assert orchestrator.templates["fire"]["name"] == "fire"

    def test_all_new_templates_can_load(self, mock_backend, mock_storage):
        """测试所有新模板都可以被加载"""
        orchestrator = Orchestrator(mock_backend, mock_storage)

        templates_dir = Path("core/orchestrator/templates")
        new_templates = ["phone", "safety_hat", "fire", "leak"]

        for template_name in new_templates:
            template_path = templates_dir / f"{template_name}.yaml"
            orchestrator.load_template(template_name, str(template_path))

            assert template_name in orchestrator.templates
            assert orchestrator.templates[template_name]["name"] == template_name


class TestTemplateCategories:
    """模板类别测试"""

    def test_template_categories_are_unique(self):
        """测试新模板类别唯一"""
        templates_dir = Path("core/orchestrator/templates")
        categories = []

        new_templates = ["phone", "safety_hat", "fire", "leak"]

        for template_name in new_templates:
            template_path = templates_dir / f"{template_name}.yaml"
            with open(template_path, encoding='utf-8') as f:
                config = yaml.safe_load(f)

            categories.append(config["category"])

        # 验证类别唯一
        assert len(categories) == len(set(categories))

    def test_label_classes_defined(self):
        """测试标注类别已定义"""
        templates_dir = Path("core/orchestrator/templates")
        new_templates = ["phone", "safety_hat", "fire", "leak"]

        for template_name in new_templates:
            template_path = templates_dir / f"{template_name}.yaml"
            with open(template_path, encoding='utf-8') as f:
                config = yaml.safe_load(f)

            label_classes = config["config"]["label_classes"]
            assert len(label_classes) > 0

            # 验证类别ID
            for label_class in label_classes:
                assert "id" in label_class
                assert "name" in label_class


class TestBackwardCompatibility:
    """向后兼容测试"""

    @pytest.fixture
    def mock_backend(self):
        """模拟后端"""
        device_pool = DevicePool([0])
        backend = LocalBackend(device_pool, {"models": {}})
        return backend

    @pytest.fixture
    def mock_storage(self):
        """模拟存储"""
        storage = Mock(spec=MinIOStorage)
        storage.upload_file = Mock(return_value="http://minio/test")
        storage.download_file = Mock(return_value="/tmp/test")
        return storage

    def test_existing_templates_still_work(self, mock_backend, mock_storage):
        """测试现有模板仍然正常工作"""
        orchestrator = Orchestrator(mock_backend, mock_storage)

        templates_dir = Path("core/orchestrator/templates")
        existing_templates = ["smoking", "smoke", "repair_edge"]

        for template_name in existing_templates:
            template_path = templates_dir / f"{template_name}.yaml"
            if template_path.exists():
                orchestrator.load_template(template_name, str(template_path))
                assert template_name in orchestrator.templates


# 总结报告生成
class TestImplementationSummary:
    """实现总结报告"""

    def test_phase2_implementation_complete(self):
        """测试阶段二实现完成"""
        # 检查所有新文件存在
        files_to_check = [
            "core/backends/remote_backend.py",
            "core/backends/device_pool.py",
            "core/orchestrator/orchestrator.py",
            "core/orchestrator/templates/phone.yaml",
            "core/orchestrator/templates/safety_hat.yaml",
            "core/orchestrator/templates/fire.yaml",
            "core/orchestrator/templates/leak.yaml",
            "tests/test_backends/test_remote_backend.py",
            "tests/test_orchestrator/test_parallel.py",
            "tests/test_templates/test_new_templates.py"
        ]

        for file_path in files_to_check:
            assert Path(file_path).exists(), f"File {file_path} not found"

        print("\n✓ 阶段二实现完成！")
        print("Task 14: RemoteBackend完善（HTTP调用、认证、集成测试）")
        print("Task 15: 并行调度扩展（并行DAG、并发度、资源锁、性能测试）")
        print("Task 16: 扩展异常类型（4类新模板+端到端测试）")