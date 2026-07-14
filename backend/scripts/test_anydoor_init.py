#!/usr/bin/env python3
"""直接测试 AnyDoorBackend 初始化"""
import sys
import os

# 模拟 anydoor_backend.py 中的环境设置
anydoor_path = "/home/ubuntu/projects/AnyDoor"
dinov2_path = os.path.join(anydoor_path, "dinov2")
if anydoor_path not in sys.path:
    sys.path.insert(0, anydoor_path)
if dinov2_path not in sys.path:
    sys.path.insert(0, dinov2_path)

# 临时切换 CWD 到 AnyDoor 根目录
original_cwd = os.getcwd()
try:
    os.chdir(anydoor_path)
    print("=== 测试导入 cldm.hack (CWD=AnyDoor) ===")
    try:
        from cldm.hack import disable_verbosity
        print("cldm.hack OK")
        disable_verbosity()
        print("disable_verbosity() OK")
    except Exception as e:
        print(f"cldm.hack FAIL: {e}")
        import traceback
        traceback.print_exc()

    print()
    print("=== 测试导入 cldm.model ===")
    try:
        from cldm.model import create_model, load_state_dict
        print("cldm.model OK")
    except Exception as e:
        print(f"cldm.model FAIL: {e}")
        import traceback
        traceback.print_exc()

    print()
    print("=== 测试导入 cldm.ddim_hacked ===")
    try:
        from cldm.ddim_hacked import DDIMSampler
        print("cldm.ddim_hacked OK")
    except Exception as e:
        print(f"cldm.ddim_hacked FAIL: {e}")
        import traceback
        traceback.print_exc()
finally:
    os.chdir(original_cwd)

print()
print("=== 测试 AnyDoorBackend 初始化 ===")
sys.path.insert(0, os.path.join(os.getcwd(), "core", "backends"))
try:
    from anydoor_backend import AnyDoorBackend
    print("AnyDoorBackend 类导入 OK")
    print("尝试初始化（加载模型，可能需要较长时间）...")
    backend = AnyDoorBackend()
    print(f"AnyDoorBackend 初始化成功! device={backend.device}")
except Exception as e:
    print(f"AnyDoorBackend 初始化失败: {e}")
    import traceback
    traceback.print_exc()
