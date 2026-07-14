"""
模板版本管理器（Task 19.1）
支持模板版本管理和版本切换
"""
import yaml
from typing import Dict, List, Optional, Any
from pathlib import Path
import shutil


class TemplateVersionManager:
    """模板版本管理器"""

    def __init__(self, templates_dir: str = "backend/core/orchestrator/templates"):
        """
        初始化模板版本管理器

        Args:
            templates_dir: 模板目录路径
        """
        self.templates_dir = Path(templates_dir)
        self.version_cache: Dict[str, Dict[str, Any]] = {}

    def list_template_versions(self, template_name: str) -> List[str]:
        """
        列出模板的所有版本

        Args:
            template_name: 模板名称（如 "smoking")

        Returns:
            版本列表（如 ["v1", "v2"]）
        """
        versions = []
        template_pattern = f"{template_name}_v*.yaml"

        for file_path in self.templates_dir.glob(template_pattern):
            version_str = file_path.stem.split("_v")[1]
            versions.append(f"v{version_str}")

        # 如果没有版本文件，检查是否有基础模板
        base_template = self.templates_dir / f"{template_name}.yaml"
        if base_template.exists():
            versions.append("v1")

        return sorted(versions)

    def get_template_config(
        self,
        template_name: str,
        version: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取指定版本的模板配置

        Args:
            template_name: 模板名称
            version: 版本号（如 "v1"，默认为最新版本）

        Returns:
            模板配置字典
        """
        # 如果未指定版本，使用最新版本
        if not version:
            versions = self.list_template_versions(template_name)
            if not versions:
                raise ValueError(f"Template {template_name} has no versions")
            version = versions[-1]

        # 缓存键
        cache_key = f"{template_name}_{version}"
        if cache_key in self.version_cache:
            return self.version_cache[cache_key]

        # 查找模板文件
        if version == "v1":
            # v1版本使用基础模板文件
            template_file = self.templates_dir / f"{template_name}.yaml"
        else:
            # 其他版本使用版本文件
            template_file = self.templates_dir / f"{template_name}_{version}.yaml"

        if not template_file.exists():
            raise ValueError(f"Template {template_name} version {version} not found")

        # 加载配置
        with open(template_file, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 添加版本标记
        config['version'] = version

        # 缓存
        self.version_cache[cache_key] = config

        return config

    def create_template_version(
        self,
        template_name: str,
        version: str,
        config: Dict[str, Any]
    ) -> None:
        """
        创建新版本模板

        Args:
            template_name: 模板名称
            version: 版本号（如 "v2")
            config: 模板配置
        """
        if version == "v1":
            template_file = self.templates_dir / f"{template_name}.yaml"
        else:
            template_file = self.templates_dir / f"{template_name}_{version}.yaml"

        # 添加版本标记
        config['version'] = version

        # 保存配置
        with open(template_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False)

        # 更新缓存
        cache_key = f"{template_name}_{version}"
        self.version_cache[cache_key] = config

    def delete_template_version(
        self,
        template_name: str,
        version: str
    ) -> None:
        """
        删除指定版本模板

        Args:
            template_name: 模板名称
            version: 版本号

        Raises:
            ValueError: 当删除v1版本时（基础模板）
        """
        if version == "v1":
            raise ValueError("Cannot delete v1 (base template)")

        template_file = self.templates_dir / f"{template_name}_{version}.yaml"

        if not template_file.exists():
            raise ValueError(f"Template {template_name} version {version} not found")

        # 删除文件
        template_file.unlink()

        # 清除缓存
        cache_key = f"{template_name}_{version}"
        if cache_key in self.version_cache:
            del self.version_cache[cache_key]

    def compare_versions(
        self,
        template_name: str,
        version1: str,
        version2: str
    ) -> Dict[str, Any]:
        """
        比较两个版本的模板配置差异

        Args:
            template_name: 模板名称
            version1: 版本1
            version2: 版本2

        Returns:
            差异字典
        """
        config1 = self.get_template_config(template_name, version1)
        config2 = self.get_template_config(template_name, version2)

        differences = {}

        # 比较nodes
        if config1.get('nodes') != config2.get('nodes'):
            differences['nodes'] = {
                'version1': config1.get('nodes'),
                'version2': config2.get('nodes')
            }

        # 比较config
        if config1.get('config') != config2.get('config'):
            differences['config'] = {
                'version1': config1.get('config'),
                'version2': config2.get('config')
            }

        return differences