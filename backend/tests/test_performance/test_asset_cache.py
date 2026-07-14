"""
AssetSelector缓存性能测试
验证万次调用不会万次磁盘扫描
"""
import pytest
import time
from pathlib import Path
import tempfile
import shutil
from core.utils.asset_selector import AssetSelector
from core.utils.storage import MinIOStorage


class TestAssetSelectorCache:
    """缓存性能测试"""

    def test_asset_selector_cache_hit(self):
        """测试缓存命中（第二次调用不扫描磁盘）"""
        temp_dir = tempfile.mkdtemp()
        assets_path = Path(temp_dir) / "assets"

        # 创建测试素材
        smoking_dir = assets_path / "smoking_objects"
        smoking_dir.mkdir(parents=True)
        for i in range(100):  # 100个素材
            file = smoking_dir / f"cigarette_{i}.png"
            file.touch()

        storage = MinIOStorage(endpoint="localhost:9000", access_key="minioadmin", secret_key="minioadmin")
        selector = AssetSelector(storage, str(assets_path))

        # 第一次调用（首次扫描）
        start1 = time.time()
        library1 = selector.load_asset_library()
        time1 = time.time() - start1

        # 第二次调用（缓存命中）
        start2 = time.time()
        library2 = selector.load_asset_library()
        time2 = time.time() - start2

        # 验证缓存命中（第二次调用应该快10倍以上）
        assert library1 == library2
        assert time2 < time1 / 10  # 缓存命中，速度快10倍以上

        print(f"✅ 首次扫描耗时: {time1:.4f}秒")
        print(f"✅ 缓存命中耗时: {time2:.4f}秒")
        print(f"✅ 性能提升: {time1/time2:.2f}倍")

        shutil.rmtree(temp_dir)

    def test_asset_selector_10000_calls_performance(self):
        """测试万次调用性能（验证不会万次磁盘扫描）"""
        temp_dir = tempfile.mkdtemp()
        assets_path = Path(temp_dir) / "assets"

        # 创建测试素材
        smoking_dir = assets_path / "smoking_objects"
        smoking_dir.mkdir(parents=True)
        for i in range(50):
            file = smoking_dir / f"cigarette_{i}.png"
            file.touch()

        storage = MinIOStorage(endpoint="localhost:9000", access_key="minioadmin", secret_key="minioadmin")
        selector = AssetSelector(storage, str(assets_path))

        # 首次扫描
        selector.load_asset_library()

        # 万次调用（模拟批量创建10000个任务）
        start = time.time()
        for i in range(10000):
            selector.load_asset_library()  # 每个任务都会调用一次
        total_time = time.time() - start

        # 验证万次调用耗时小于1秒（缓存命中）
        assert total_time < 1.0

        print(f"✅ 万次调用总耗时: {total_time:.4f}秒")
        print(f"✅ 平均单次耗时: {total_time/10000:.6f}秒")

        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])