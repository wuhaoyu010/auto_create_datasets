#!/usr/bin/env python3
"""修改 AnyDoor configs/anydoor.yaml 中的 DINOv2 权重路径为绝对路径"""
import os

file_path = "/home/ubuntu/projects/AnyDoor/configs/anydoor.yaml"
anydoor_root = "/home/ubuntu/projects/AnyDoor"

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

old_weight = "weight: models/dinov2_vitg14_pretrain.pth"
new_weight = f"weight: {anydoor_root}/models/dinov2_vitg14_pretrain.pth"

if old_weight in content:
    content = content.replace(old_weight, new_weight)
    print(f"替换: {old_weight} -> {new_weight}")
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("修改完成")
else:
    if new_weight in content:
        print("已经是绝对路径，无需修改")
    else:
        print(f"未找到 '{old_weight}'，请检查配置文件")

# 验证
with open(file_path, 'r', encoding='utf-8') as f:
    for i, line in enumerate(f, 1):
        if 'weight' in line and 'dinov2' in line:
            print(f"  行{i}: {line.rstrip()}")
