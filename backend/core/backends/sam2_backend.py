# backend/core/backends/sam2_backend.py
"""
SAM2模型推理backend实现
"""
import torch
import numpy as np
from PIL import Image
from typing import Dict, Any, Optional
import os
import yaml

class SAM2Backend:
    """SAM2分割模型backend"""

    def __init__(self, config_path: str = "backend/config/model_paths.yaml"):
        """初始化SAM2 backend，加载模型"""
        self.config = self._load_config(config_path)
        self.sam2_checkpoint = self.config["sam2"]["checkpoint_path"]
        self.model_type = self.config["sam2"]["model_type"]
        self.device = self._get_device()

        # 加载SAM2模型
        self._load_sam2_model()

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        if not os.path.exists(config_path):
            # 默认配置
            return {
                "sam2": {
                    "checkpoint_path": "/home/ubuntu/projects/sam2/checkpoints/sam2.1_hiera_large.pt",
                    "model_type": "sam2.1_hiera_large"
                }
            }

        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)

    def _get_device(self) -> torch.device:
        """获取推理设备"""
        if torch.cuda.is_available():
            return torch.device("cuda")
        elif torch.backends.mps.is_available():
            return torch.device("mps")
        else:
            return torch.device("cpu")

    def _load_sam2_model(self):
        """加载SAM2模型"""
        try:
            # 导入SAM2模块（需要先安装：pip install sam2）
            from sam2.build_sam import build_sam2
            from sam2.sam2_image_predictor import SAM2ImagePredictor

            # 构建SAM2模型
            sam2_model = build_sam2(self.model_type, self.sam2_checkpoint, device=self.device)

            # 创建predictor
            self.predictor = SAM2ImagePredictor(sam2_model)

            print(f"✅ SAM2模型加载成功: {self.model_type}, device={self.device}")

        except ImportError as e:
            print(f"❌ SAM2模块未安装，请执行: pip install sam2")
            print(f"   或者从源码安装: cd /home/ubuntu/projects/sam2 && pip install -e .")
            raise ImportError("SAM2 module not installed")

        except Exception as e:
            print(f"❌ SAM2模型加载失败: {str(e)}")
            raise

    def segment(self, image: np.ndarray, mask_hint: Optional[np.ndarray] = None) -> np.ndarray:
        """
        执行SAM2精细分割

        Args:
            image: 输入图像（RGB，numpy array）
            mask_hint: 粗mask提示（可选，numpy array）

        Returns:
            refined_mask: 精细分割结果（numpy array，二值图）
        """
        try:
            # 设置图像
            self.predictor.set_image(image)

            # 如果有mask提示，使用mask作为提示
            if mask_hint is not None:
                # 确保mask是单通道
                if len(mask_hint.shape) == 3:
                    mask_hint = mask_hint[:, :, 0]

                # 从mask中提取点提示（选取mask区域的几个点）
                # 这里简单实现：选取mask区域的中心点和边缘点
                mask_points = np.where(mask_hint > 0)

                if len(mask_points[0]) > 0:
                    # 选取几个代表性点
                    y_coords = mask_points[0]
                    x_coords = mask_points[1]

                    # 选取中心点
                    center_y = int(np.mean(y_coords))
                    center_x = int(np.mean(x_coords))

                    # 选取边缘点（简化：选取几个随机点）
                    num_points = min(10, len(y_coords))
                    selected_indices = np.random.choice(len(y_coords), num_points, replace=False)

                    point_coords = np.array([[x_coords[i], y_coords[i]] for i in selected_indices])
                    point_labels = np.ones(num_points)  # 所有点都是前景点

                    # 使用点提示进行分割
                    masks, scores, logits = self.predictor.predict(
                        point_coords=point_coords,
                        point_labels=point_labels,
                        multimask_output=True
                    )

                    # 选择得分最高的mask
                    best_mask_idx = np.argmax(scores)
                    refined_mask = masks[best_mask_idx]

                    # 确保mask是uint8格式（0或255）
                    refined_mask = (refined_mask * 255).astype(np.uint8)

                    return refined_mask

            # 如果没有mask提示，使用自动分割（整张图像分割）
            # SAM2的自动分割模式
            masks, scores, logits = self.predictor.predict(
                multimask_output=True
            )

            # 选择得分最高的mask
            best_mask_idx = np.argmax(scores)
            refined_mask = masks[best_mask_idx]

            # 确保mask是uint8格式（0或255）
            refined_mask = (refined_mask * 255).astype(np.uint8)

            return refined_mask

        except Exception as e:
            print(f"❌ SAM2分割失败: {str(e)}")
            # 返回空mask作为fallback
            return np.zeros(image.shape[:2], dtype=np.uint8)

    def segment_with_box(self, image: np.ndarray, box: np.ndarray) -> np.ndarray:
        """
        使用box提示进行SAM2分割

        Args:
            image: 输入图像（RGB，numpy array）
            box: box坐标（[x1, y1, x2, y2]）

        Returns:
            refined_mask: 精细分割结果（numpy array，二值图）
        """
        try:
            # 设置图像
            self.predictor.set_image(image)

            # 使用box提示进行分割
            masks, scores, logits = self.predictor.predict(
                box=box,
                multimask_output=True
            )

            # 选择得分最高的mask
            best_mask_idx = np.argmax(scores)
            refined_mask = masks[best_mask_idx]

            # 确保mask是uint8格式（0或255）
            refined_mask = (refined_mask * 255).astype(np.uint8)

            return refined_mask

        except Exception as e:
            print(f"❌ SAM2分割失败: {str(e)}")
            return np.zeros(image.shape[:2], dtype=np.uint8)