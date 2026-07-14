"""
AssetSelector动态加载测试
验证从本地目录扫描素材
"""
import pytest
from pathlib import Path
import tempfile
import shutil
from core.utils.asset_selector import AssetSelector
from core.utils.storage import MinIOStorage


@pytest.mark.anyio
class TestAssetSelectorDynamic:
    """动态素材加载测试"""

    async def test_asset_selector_dynamic_loading(self):
        """测试动态扫描本地目录"""
        # 使用临时目录
        temp_dir = tempfile.mkdtemp()
        assets_path = Path(temp_dir) / "assets"

        # 创建测试素材目录
        smoking_dir = assets_path / "smoking_objects"
        smoking_dir.mkdir(parents=True)

        # 创建测试文件
        for i in range(5):
            file = smoking_dir / f"cigarette_{i}.png"
            file.touch()

        # 创建AssetSelector
        storage = MinIOStorage(
            endpoint="localhost:9000",
            access_key="minioadmin",
            secret_key="minioadmin"
        )
        selector = AssetSelector(storage, str(assets_path))

        # 加载素材库
        library = selector.load_asset_library()

        # 验证动态加载
        assert "smoking_objects" in library
        assert len(library["smoking_objects"]) == 5
        assert all(ref.startswith("file://") for ref in library["smoking_objects"])

        # 验证随机选取
        selected = selector.random_select("smoking_objects", 3)
        assert len(selected) == 3

        # 清理
        shutil.rmtree(temp_dir)

    async def test_asset_selector_create_if_not_exists(self):
        """测试自动创建测试数据"""
        # 使用不存在目录
        temp_dir = tempfile.mkdtemp()
        assets_path = Path(temp_dir) / "assets_new"

        storage = MinIOStorage(
            endpoint="localhost:9000",
            access_key="minioadmin",
            secret_key="minioadmin"
        )
        selector = AssetSelector(storage, str(assets_path))

        # 加载素材库（会自动创建测试数据）
        library = selector.load_asset_library()

        # 验证自动创建
        assert assets_path.exists()
        assert len(library) >= 3  # 至少创建3个分类

        # 清理
        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])