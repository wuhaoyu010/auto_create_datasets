"""生成 Phase 3 quality 模式合成图片的拼接预览图"""
import cv2
import numpy as np
import os

quality_dir = r"e:\project\auto_create_datasets\backend\phase3_comparison\quality"
output_path = os.path.join(quality_dir, "quality_preview.jpg")

# 加载 3 张图片
images = []
for i in range(1, 4):
    path = os.path.join(quality_dir, f"task{i}.jpg")
    img = cv2.imread(path)
    if img is None:
        print(f"无法读取: {path}")
        exit(1)
    print(f"task{i}.jpg: shape={img.shape}, size={os.path.getsize(path)} bytes")
    images.append(img)

# 统一高度（取最小高度）
min_h = min(img.shape[0] for img in images)
resized = []
for img in images:
    if img.shape[0] != min_h:
        ratio = min_h / img.shape[0]
        new_w = int(img.shape[1] * ratio)
        img = cv2.resize(img, (new_w, min_h))
    resized.append(img)

# 横向拼接，加 10px 间隔
gap = 10
total_w = sum(img.shape[1] for img in resized) + gap * (len(resized) - 1)
canvas = np.full((min_h, total_w, 3), 255, dtype=np.uint8)

x = 0
for i, img in enumerate(resized):
    canvas[:, x:x+img.shape[1]] = img
    x += img.shape[1] + gap

# 添加标签
for i, img in enumerate(resized):
    label = f"Quality Task {i+1}"
    cv2.putText(canvas, label, (x - img.shape[1] - gap + 10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

cv2.imwrite(output_path, canvas, [cv2.IMWRITE_JPEG_QUALITY, 90])
print(f"\n拼接图已生成: {output_path}")
print(f"总尺寸: {canvas.shape}")
