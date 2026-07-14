# backend/core/backends/lama_backend.py
"""
LaMa模型推理backend实现
用于图像修补（image inpainting/repair）
"""
import torch
import cv2
import numpy as np
from PIL import Image
from typing import Dict, Any, Optional
import os
import yaml


class LaMaBackend:
    """LaMa图像修补模型backend"""

    def __init__(self, config_path: str = "backend/config/model_paths.yaml"):
        """初始化LaMa backend，加载模型"""
        self.config = self._load_config(config_path)
        self.checkpoint_path = self.config["lama"]["checkpoint_path"]
        self.device = self._get_device()

        # 模型实例
        self.model = None

        # 加载LaMa模型
        self._load_lama_model()

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        if not os.path.exists(config_path):
            # 默认配置
            return {
                "lama": {
                    "checkpoint_path": "/home/ubuntu/projects/lama/big-lama/models/best.ckpt"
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

    def _load_lama_model(self):
        """加载LaMa模型"""
        try:
            # 设置环境变量（限制线程数）
            os.environ['OMP_NUM_THREADS'] = '1'
            os.environ['OPENBLAS_NUM_THREADS'] = '1'
            os.environ['MKL_NUM_THREADS'] = '1'
            os.environ['VECLIB_MAXIMUM_THREADS'] = '1'
            os.environ['NUMEXPR_NUM_THREADS'] = '1'

            # 导入LaMa相关模块
            import sys
            lama_path = "/home/ubuntu/projects/lama"
            if lama_path not in sys.path:
                sys.path.insert(0, lama_path)

            from omegaconf import OmegaConf
            from saicinpainting.training.trainers import load_checkpoint

            # 加载训练配置
            # checkpoint目录应该包含config.yaml
            checkpoint_dir = os.path.dirname(self.checkpoint_path)
            config_path = os.path.join(checkpoint_dir, "config.yaml")

            if not os.path.exists(config_path):
                # 如果checkpoint目录没有config.yaml，尝试从项目根目录加载
                config_path = os.path.join(lama_path, "configs/training/default.yaml")

            if os.path.exists(config_path):
                with open(config_path, 'r') as f:
                    train_config = OmegaConf.create(yaml.safe_load(f))
            else:
                # 使用默认配置
                train_config = OmegaConf.create({
                    "training_model": {
                        "kind": "default",
                        "predict_only": True
                    },
                    "visualizer": {
                        "kind": "noop"
                    },
                    "generator": {
                        "kind": "default"
                    }
                })

            # 设置为predict_only模式
            train_config.training_model.predict_only = True
            train_config.visualizer.kind = 'noop'

            # 加载checkpoint
            self.model = load_checkpoint(
                train_config,
                self.checkpoint_path,
                strict=False,
                map_location='cpu'
            )

            # Freeze模型
            self.model.freeze()

            # 移动到目标设备
            self.model.to(self.device)

            print(f"✅ LaMa模型加载成功，device={self.device}")

        except ImportError as e:
            print(f"❌ LaMa模块未安装或导入失败: {str(e)}")
            print(f"   请确保LaMa项目在: /home/ubuntu/projects/lama")
            raise ImportError(f"LaMa module not available: {str(e)}")

        except FileNotFoundError as e:
            print(f"❌ LaMa模型文件不存在: {str(e)}")
            raise

        except Exception as e:
            print(f"❌ LaMa模型加载失败: {str(e)}")
            raise

    def repair(self, image: np.ndarray) -> np.ndarray:
        """
        执行图像修补

        Args:
            image: 输入图像（RGB，numpy array）

        Returns:
            repaired_image: 修补后的图像（numpy array）
        """
        try:
            # 检测需要修补的区域（自动检测边缘、锯齿等）
            mask = self._detect_repair_regions(image)

            # 如果没有需要修补的区域，直接返回原图
            if mask is None or mask.sum() == 0:
                return image

            # 执行修补
            repaired_image = self._inpaint(image, mask)

            return repaired_image

        except Exception as e:
            print(f"❌ LaMa修补失败: {str(e)}")
            # Fallback: 返回原图
            return image

    def _detect_repair_regions(self, image: np.ndarray) -> np.ndarray:
        """
        自动检测需要修补的区域

        检测策略：
        1. 检测边缘锯齿（使用边缘检测）
        2. 检测明显的artifacts（使用对比度检测）
        3. 检测阴影缺失区域（使用亮度检测）

        Args:
            image: 输入图像

        Returns:
            mask: 需要修补的区域mask
        """
        try:
            # 简化实现：检测图像边缘和artifacts
            gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)

            # 1. 边缘检测（寻找锯齿）
            edges = cv2.Canny(gray, 50, 150)

            # 2. 扩展边缘区域（需要修补的区域）
            kernel = np.ones((5, 5), np.uint8)
            dilated_edges = cv2.dilate(edges, kernel, iterations=2)

            # 3. 检测对比度异常区域（可能的artifacts）
            # 计算局部对比度
            blur = cv2.GaussianBlur(gray, (21, 21), 0)
            contrast = cv2.absdiff(gray, blur)

            # 高对比度区域可能是artifacts
            contrast_mask = (contrast > 50).astype(np.uint8) * 255

            # 合并两个mask
            combined_mask = cv2.bitwise_or(dilated_edges, contrast_mask)

            # 轻微扩展mask以确保覆盖完整区域
            final_mask = cv2.dilate(combined_mask, kernel, iterations=1)

            return final_mask

        except Exception as e:
            print(f"⚠️ 自动检测修补区域失败: {str(e)}")
            # 返回空mask
            return np.zeros(image.shape[:2], dtype=np.uint8)

    def _inpaint(self, image: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """
        使用LaMa模型执行inpainting

        Args:
            image: 输入图像（RGB）
            mask: 需要修补的区域mask

        Returns:
            inpainted_image: 修补后的图像
        """
        try:
            # 导入辅助函数
            from saicinpainting.evaluation.utils import move_to_device
            from torch.utils.data._utils.collate import default_collate

            # 准备输入数据
            # LaMa期望输入格式：{'image': tensor, 'mask': tensor}

            # 转换图像为tensor
            image_tensor = torch.from_numpy(image).float() / 255.0
            image_tensor = image_tensor.permute(2, 0, 1)  # HWC -> CHW

            # 转换mask为tensor
            mask_tensor = torch.from_numpy(mask).float() / 255.0
            mask_tensor = mask_tensor.unsqueeze(0)  # HW -> 1HW

            # 创建batch
            batch = {
                'image': image_tensor.unsqueeze(0),  # CHW -> BCHW
                'mask': mask_tensor.unsqueeze(0)  # 1HW -> B1HW
            }

            # 移动到设备
            batch = move_to_device(batch, self.device)

            # 处理mask（二值化）
            batch['mask'] = (batch['mask'] > 0).float()

            # 执行推理
            with torch.no_grad():
                output = self.model(batch)

            # 提取修补结果
            # output应该包含'inpainted'或'predicted_image'
            inpainted_key = 'inpainted' if 'inpainted' in output else 'predicted_image'
            inpainted_tensor = output[inpainted_key][0]  # BCHW -> CHW

            # 转换回numpy array
            inpainted = inpainted_tensor.permute(1, 2, 0).cpu().numpy()  # CHW -> HWC
            inpainted = np.clip(inpainted * 255, 0, 255).astype(np.uint8)

            return inpainted

        except Exception as e:
            print(f"❌ LaMa inpaint失败: {str(e)}")
            raise

    def repair_with_mask(self, image: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """
        使用指定mask执行修补

        Args:
            image: 输入图像
            mask: 修补区域mask（用户指定）

        Returns:
            repaired_image: 修补后的图像
        """
        try:
            # 直接使用用户提供的mask进行修补
            return self._inpaint(image, mask)

        except Exception as e:
            print(f"❌ LaMa修复失败: {str(e)}")
            return image