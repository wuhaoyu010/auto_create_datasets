"""OneFormer 真实分割测试（需 GPU + 模型下载）

验证：
1. OneFormer 模型能加载并分割
2. 输出语义图形状/类别正确
3. 缓存生效（第二次 <10ms）
4. 同一图二次分割结果一致
"""
import sys
import time
sys.path.insert(0, "/home/ubuntu/projects/auto_create_datasets/backend")

import numpy as np
from core.synthesis.segmentation import OneFormerSegmenter, SemanticCache
from core.synthesis.segmentation.ade20k_labels import get_label_name

print("=== OneFormer 真实分割测试 ===\n")

# 1. 创建测试图像（上半灰模拟天空，下半绿模拟地面）
test_image = np.zeros((480, 640, 3), dtype=np.uint8)
test_image[:200, :] = [180, 180, 180]  # 上半浅灰（天空）
test_image[200:, :] = [50, 120, 50]    # 下半绿（地面）

segmenter = OneFormerSegmenter.get_instance()

# 2. 首次分割（会触发模型加载 + 下载）
print("[1/4] 首次分割（含模型加载/下载）...")
t0 = time.time()
semantic_map = segmenter.segment(test_image)
t1 = time.time()
print(f"  耗时: {t1-t0:.2f}s")

if semantic_map is None:
    print("  ❌ 分割失败，退出")
    sys.exit(1)

print(f"  输出形状: {semantic_map.shape}")
print(f"  dtype: {semantic_map.dtype}")
print(f"  类别范围: {semantic_map.min()} - {semantic_map.max()}")
unique = np.unique(semantic_map)
print(f"  检测到 {len(unique)} 个类别:")
for idx in unique:
    name = get_label_name(int(idx))
    count = int((semantic_map == idx).sum())
    print(f"    {idx:3d} {name:20s}  {count:>8d} px")

# 3. 测试缓存
print("\n[2/4] 语义图缓存测试...")
cache = SemanticCache(cache_dir="/tmp/semantic_cache_test")
cache.set("test_bg_001", semantic_map)

t0 = time.time()
cached = cache.get("test_bg_001")
t1 = time.time()
print(f"  缓存命中耗时: {(t1-t0)*1000:.2f}ms")
print(f"  缓存数据一致: {np.array_equal(cached, semantic_map)}")

# 4. 第二次分割（模型已加载，应更快）
print("\n[3/4] 第二次分割（模型已加载）...")
t0 = time.time()
semantic_map2 = segmenter.segment(test_image)
t1 = time.time()
print(f"  耗时: {t1-t0:.2f}s")
print(f"  两次结果一致: {np.array_equal(semantic_map, semantic_map2)}")

# 5. 区域分布统计（验证天空/地面是否被识别）
print("\n[4/4] 区域分布验证...")
upper = semantic_map[:200, :]
lower = semantic_map[200:, :]
upper_labels = np.unique(upper, return_counts=True)
lower_labels = np.unique(lower, return_counts=True)
print("  上半部分主要类别:")
for idx, cnt in zip(*upper_labels):
    print(f"    {get_label_name(int(idx)):20s}  {int(cnt):>8d} px")
print("  下半部分主要类别:")
for idx, cnt in zip(*lower_labels):
    print(f"    {get_label_name(int(idx)):20s}  {int(cnt):>8d} px")

print("\n=== 测试完成 ===")
