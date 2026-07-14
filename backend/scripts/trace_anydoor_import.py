#!/usr/bin/env python3
"""详细追踪 AnyDoor cldm.hack 导入失败"""
import sys
import traceback

sys.path.insert(0, '/home/ubuntu/projects/AnyDoor')

print("=== 测试导入 open_clip ===")
try:
    import open_clip
    print(f"open_clip version: {open_clip.__version__}")
    print(f"open_clip path: {open_clip.__file__}")
except Exception as e:
    print(f"open_clip FAIL: {e}")
    traceback.print_exc()

print()
print("=== 测试导入 open_clip.transform ===")
try:
    from open_clip.transform import image_transform
    print("open_clip.transform OK")
except Exception as e:
    print(f"open_clip.transform FAIL: {e}")
    traceback.print_exc()

print()
print("=== 测试导入 ldm.util ===")
try:
    from ldm.util import default, count_params
    print("ldm.util OK")
except Exception as e:
    print(f"ldm.util FAIL: {e}")
    traceback.print_exc()

print()
print("=== 测试导入 ldm.modules.encoders.modules ===")
try:
    import ldm.modules.encoders.modules
    print("ldm.modules.encoders.modules OK")
except Exception as e:
    print(f"ldm.modules.encoders.modules FAIL: {e}")
    traceback.print_exc()

print()
print("=== 测试导入 ldm.modules.attention ===")
try:
    import ldm.modules.attention
    print("ldm.modules.attention OK")
except Exception as e:
    print(f"ldm.modules.attention FAIL: {e}")
    traceback.print_exc()

print()
print("=== 测试导入 cldm.hack ===")
try:
    from cldm.hack import disable_verbosity
    print("cldm.hack OK")
except Exception as e:
    print(f"cldm.hack FAIL: {e}")
    traceback.print_exc()
