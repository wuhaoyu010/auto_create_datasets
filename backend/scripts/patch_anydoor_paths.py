#!/usr/bin/env python3
"""修改 AnyDoor ldm/modules/encoders/modules.py 使用绝对路径"""
import os

file_path = "/home/ubuntu/projects/AnyDoor/ldm/modules/encoders/modules.py"
backup_path = file_path + ".bak"

# 备份
if not os.path.exists(backup_path):
    import shutil
    shutil.copy2(file_path, backup_path)
    print(f"备份到 {backup_path}")

# 读取
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 替换相对路径为绝对路径
old_config_path = "config_path = './configs/anydoor.yaml'"
new_config_path = "config_path = '/home/ubuntu/projects/AnyDoor/configs/anydoor.yaml'"

if old_config_path in content:
    content = content.replace(old_config_path, new_config_path)
    print(f"替换 config_path: {old_config_path} -> {new_config_path}")
else:
    print(f"未找到 '{old_config_path}'，可能已替换或路径不同")
    # 检查是否已经是绝对路径
    if new_config_path in content:
        print("config_path 已经是绝对路径，无需修改")

# 写回
with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("修改完成")

# 验证
with open(file_path, 'r', encoding='utf-8') as f:
    for i, line in enumerate(f, 1):
        if 'config_path' in line and i > 260 and i < 285:
            print(f"  行{i}: {line.rstrip()}")
