"""
素材随机选择器（Task 17.2）
从素材库中随机选取指定数量的对象
"""
import random
from typing import List, Dict, Optional
from pathlib import Path
import yaml
from core.utils.storage import MinIOStorage


class AssetSelector:
    """素材随机选择器"""

    def __init__(self, storage: MinIOStorage, asset_library_path: str = "assets"):
        """
        初始化素材选择器

        Args:
            storage: MinIO存储服务
            asset_library_path: 素材库根路径
        """
        self.storage = storage
        self.asset_library_path = asset_library_path
        self._asset_cache: Dict[str, List[str]] = {}

    def load_asset_library(self) -> Dict[str, List[str]]:
        """
        加载素材库（扫描本地assets目录，首次扫描后缓存）

        Returns:
            素材分类字典 {category: [asset_refs]}
        """
        # 如果缓存存在且不为空，直接返回缓存（避免万次磁盘扫描）
        if self._asset_cache:
            return self._asset_cache

        # 首次扫描本地assets目录
        assets_root = Path(self.asset_library_path)

        if not assets_root.exists():
            # 如果本地目录不存在，创建测试数据
            print(f"⚠️ assets目录不存在，创建测试数据: {assets_root}")
            assets_root.mkdir(parents=True, exist_ok=True)

            # 创建示例素材目录
            for category in ["smoking_objects", "fire_objects", "backgrounds_indoor"]:
                category_path = assets_root / category
                category_path.mkdir(exist_ok=True)

                # 创建示例文件
                for i in range(5):
                    file_path = category_path / f"sample_{i}.png"
                    file_path.touch()

        # 扫描真实文件（仅首次）
        asset_library = {}
        for category_dir in assets_root.iterdir():
            if category_dir.is_dir():
                category = category_dir.name
                files = []

                for file in category_dir.iterdir():
                    if file.is_file() and file.suffix.lower() in ['.png', '.jpg', '.jpeg']:
                        # 使用相对路径作为引用
                        file_ref = f"file://{file.absolute()}"
                        files.append(file_ref)

                if files:
                    asset_library[category] = files

        # 缓存到内存（后续直接返回）
        self._asset_cache = asset_library
        print(f"✅ 加载素材库: {len(asset_library)}个分类, 共{sum(len(v) for v in asset_library.values())}个素材")
        return asset_library

    def get_category_assets(self, category: str) -> List[str]:
        """
        获取指定分类的所有素材

        Args:
            category: 素材分类名称

        Returns:
            素材引用列表
        """
        if not self._asset_cache:
            self.load_asset_library()

        return self._asset_cache.get(category, [])

    def random_select(
        self,
        category: str,
        count: int,
        allow_duplicates: bool = False
    ) -> List[str]:
        """
        从指定分类随机选取素材

        Args:
            category: 素材分类名称
            count: 选取数量
            allow_duplicates: 是否允许重复

        Returns:
            选中的素材引用列表

        Raises:
            ValueError: 当素材数量不足且不允许重复时
        """
        assets = self.get_category_assets(category)

        if not assets:
            raise ValueError(f"Category '{category}' has no assets")

        if not allow_duplicates and count > len(assets):
            raise ValueError(
                f"Category '{category}' has only {len(assets)} assets, "
                f"but requested {count} without duplicates"
            )

        if allow_duplicates:
            # 允许重复，随机选取（可能重复）
            selected = random.choices(assets, k=count)
        else:
            # 不允许重复，随机采样
            selected = random.sample(assets, min(count, len(assets)))

        return selected

    def random_select_batch(
        self,
        selections: List[Dict[str, any]]
    ) -> Dict[str, List[str]]:
        """
        批量随机选取多个分类的素材

        Args:
            selections: 选取配置列表 [{"category": "smoking_objects", "count": 3, "allow_duplicates": False}]

        Returns:
            选取结果字典 {"smoking_objects": [refs], ...}
        """
        results = {}
        for selection in selections:
            category = selection.get("category")
            count = selection.get("count", 1)
            allow_duplicates = selection.get("allow_duplicates", False)

            results[category] = self.random_select(
                category,
                count,
                allow_duplicates
            )

        return results

    def validate_selection(
        self,
        category: str,
        count: int,
        allow_duplicates: bool = False
    ) -> bool:
        """
        验证选取是否可行

        Args:
            category: 素材分类名称
            count: 选取数量
            allow_duplicates: 是否允许重复

        Returns:
            是否可行
        """
        try:
            assets = self.get_category_assets(category)

            if not assets:
                return False

            if not allow_duplicates and count > len(assets):
                return False

            return True
        except Exception:
            return False